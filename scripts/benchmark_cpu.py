"""CPU & Latency Benchmarking Script for RVCE Campus Information Assistant.
Monitors container CPU % and memory in real time during RAG queries.
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
import requests

BACKEND_URL = "http://127.0.0.1:8000"
CONTAINER_NAME = "rvce-backend"

BENCHMARK_QUERIES = [
    "Who is the principal of RVCE?",
    "What are the CSE department details?",
    "What clubs are available at RVCE?",
    "Explain the admission process.",
    "Retrieve information involving multiple documents.",
]

class DockerStatsMonitor:
    def __init__(self, container_name: str = CONTAINER_NAME):
        self.container_name = container_name
        self.running = False
        self.samples = []
        self._thread = None

    def start(self):
        self.running = True
        self.samples = []
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self) -> dict:
        self.running = False
        if self._thread:
            self._thread.join(timeout=3)
        if not self.samples:
            return {"peak_cpu_percent": 0.0, "avg_cpu_percent": 0.0, "peak_mem_mb": 0.0}

        cpus = [s["cpu"] for s in self.samples]
        mems = [s["mem_mb"] for s in self.samples]
        return {
            "sample_count": len(self.samples),
            "peak_cpu_percent": round(max(cpus), 2),
            "avg_cpu_percent": round(sum(cpus) / len(cpus), 2),
            "peak_mem_mb": round(max(mems), 2),
            "min_mem_mb": round(min(mems), 2),
        }

    def _monitor_loop(self):
        cmd = [
            "docker", "stats", "--no-stream",
            "--format", "{{.CPUPerc}}\t{{.MemUsage}}",
            self.container_name,
        ]
        while self.running:
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
                line = res.stdout.strip()
                if line and "\t" in line:
                    cpu_str, mem_str = line.split("\t", 1)
                    cpu_val = float(cpu_str.replace("%", "").strip() or 0.0)
                    mem_part = mem_str.split("/")[0].strip()
                    mem_mb = 0.0
                    if "GiB" in mem_part:
                        mem_mb = float(mem_part.replace("GiB", "").strip()) * 1024
                    elif "MiB" in mem_part:
                        mem_mb = float(mem_part.replace("MiB", "").strip())
                    self.samples.append({"cpu": cpu_val, "mem_mb": mem_mb, "time": time.time()})
            except Exception:
                pass
            time.sleep(0.5)

def run_benchmark(label: str = "baseline") -> dict:
    print(f"\n========================================================")
    print(f" STARTING BENCHMARK: {label.upper()}")
    print(f"========================================================")

    # 1. Warm-up health check
    try:
        health_res = requests.get(f"{BACKEND_URL}/health", timeout=10)
        print("Backend Health:", health_res.json())
    except Exception as e:
        print("Backend unreachable:", e)
        return {"error": str(e)}

    results = []

    for idx, q in enumerate(BENCHMARK_QUERIES, 1):
        print(f"\n[{idx}/5] Query: '{q}'")
        monitor = DockerStatsMonitor()
        monitor.start()

        t0 = time.time()
        try:
            resp = requests.post(
                f"{BACKEND_URL}/query",
                json={"query": q, "top_k": 3},
                timeout=180,
            )
            elapsed = round(time.time() - t0, 3)
            stats = monitor.stop()

            if resp.status_code == 200:
                data = resp.json()
                answer_snippet = data.get("answer", "")[:120].replace("\n", " ") + "..."
                token_est = len(data.get("answer", "").split())
                rec = {
                    "query_index": idx,
                    "query": q,
                    "status_code": 200,
                    "total_latency_sec": elapsed,
                    "api_latency_sec": data.get("latency_seconds"),
                    "peak_cpu_percent": stats.get("peak_cpu_percent", 0.0),
                    "avg_cpu_percent": stats.get("avg_cpu_percent", 0.0),
                    "peak_mem_mb": stats.get("peak_mem_mb", 0.0),
                    "token_count": token_est,
                    "chunk_count": data.get("retrieved_chunk_count", 0),
                    "doc_ids": data.get("retrieved_doc_ids", []),
                    "citations": data.get("citations", []),
                    "verified_citations": data.get("verified_citations", []),
                    "is_grounded": data.get("is_grounded", False),
                    "answer_preview": answer_snippet,
                }
                print(f"  --> Status: 200 | Latency: {elapsed}s | Peak CPU: {stats.get('peak_cpu_percent')}% | Peak RAM: {stats.get('peak_mem_mb')}MB")
                print(f"  --> Answer Preview: {answer_snippet}")
                results.append(rec)
            else:
                print(f"  --> HTTP {resp.status_code} in {elapsed}s")
                results.append({"query_index": idx, "query": q, "status_code": resp.status_code, "latency": elapsed})
        except Exception as e:
            elapsed = round(time.time() - t0, 3)
            stats = monitor.stop()
            print(f"  --> FAILED in {elapsed}s: {e}")
            results.append({"query_index": idx, "query": q, "status_code": 500, "error": str(e), "latency": elapsed})

        time.sleep(2)  # Cooldown between queries

    summary = {
        "benchmark_label": label,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_queries": len(BENCHMARK_QUERIES),
        "successful_queries": len([r for r in results if r.get("status_code") == 200]),
        "avg_latency_sec": round(sum(r.get("total_latency_sec", 0) for r in results if r.get("status_code") == 200) / max(1, len([r for r in results if r.get("status_code") == 200])), 2),
        "peak_cpu_observed": max([r.get("peak_cpu_percent", 0.0) for r in results] or [0.0]),
        "avg_cpu_observed": round(sum(r.get("avg_cpu_percent", 0.0) for r in results) / max(1, len(results)), 2),
        "peak_ram_mb": max([r.get("peak_mem_mb", 0.0) for r in results] or [0.0]),
        "query_results": results,
    }

    out_file = Path(f"data/reports/benchmark_{label}.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(summary, indent=2))
    print(f"\nSaved benchmark results to {out_file}")
    return summary

if __name__ == "__main__":
    lbl = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    run_benchmark(lbl)
