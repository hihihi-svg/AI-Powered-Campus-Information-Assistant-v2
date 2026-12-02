"""
Phase 3 Continuous & Controlled Synthetic-User RAG Drift Simulation Worker.

Features:
  - Sequential 5-stage gradual drift schedule (96 reproducible questions per cycle)
  - Single-instance duplicate-worker protection (fcntl flock on Linux / lockfile)
  - Pause, Resume, Graceful Shutdown (SIGTERM/SIGINT), Status, One-Cycle, and Continuous modes
  - Backend health gating & HTTP 429 exponential backoff to protect real production users
  - Uses existing Azure backend embedding engine (/drift/simulation/embed) and exposes
    all `rag_drift_simulation_*` Prometheus metrics via (/drift/simulation/record)
  - Attaches privacy-safe LangSmith trace metadata (drift_simulation=true, drift_type,
    drift_stage, simulation_cycle, question_id)
  - Persists every question outcome immediately to JSONL + state JSON + rotating log
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

# Allow execution from repo root or monitoring/drift/
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from monitoring.drift.drift_detector import Phase3DriftDetector
from monitoring.drift.drift_evaluator import evaluate_response

DRIFT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = DRIFT_DIR / "drift_config.yaml"
BANK_PATH = DRIFT_DIR / "drift_query_bank.json"
LOGS_DIR = DRIFT_DIR / "logs"
LOCK_FILE = LOGS_DIR / "worker.lock"
PAUSE_FILE = LOGS_DIR / "worker.pause"
STOP_FILE = LOGS_DIR / "worker.stop"
STATE_FILE = LOGS_DIR / "worker_state.json"
RESULTS_JSONL = LOGS_DIR / "validation_96_results.jsonl"
SUMMARY_JSON = LOGS_DIR / "validation_96_summary.json"
WORKER_LOG = LOGS_DIR / "worker.log"


def setup_logger() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("phase3_drift_simulator")
    log.setLevel(logging.INFO)
    if not log.handlers:
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        fh = logging.FileHandler(WORKER_LOG, encoding="utf-8")
        fh.setFormatter(fmt)
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        log.addHandler(fh)
        log.addHandler(sh)
    return log


def http_json(
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
) -> tuple[int, Dict[str, str], Any]:
    req_headers = dict(headers or {})
    data = None
    method = "GET"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
        method = "POST"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw
            return resp.status, resp_headers, parsed
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, {}, {"error": raw[:300]}


def acquire_single_instance_lock() -> Any:
    """Prevents duplicate worker instances using an OS-level advisory flock."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK_FILE, "w", encoding="utf-8")
    try:
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        pass
    except OSError as exc:
        fh.close()
        raise RuntimeError(f"Another drift simulator worker is already running (lock: {LOCK_FILE})") from exc
    fh.write(f"{os.getpid()}\n")
    fh.flush()
    return fh


def load_config() -> Dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def load_ordered_stages_and_questions(config: Dict[str, Any]) -> List[tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    bank = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    by_cat: Dict[str, List[Dict[str, Any]]] = {}
    for q in bank["questions"]:
        by_cat.setdefault(q["category"], []).append(q)
    for cat in by_cat:
        by_cat[cat].sort(key=lambda x: int(x["progression_rank"]))

    ordered: List[tuple[Dict[str, Any], List[Dict[str, Any]]]] = []
    for st in sorted(config["stages"], key=lambda s: int(s["order"])):
        st_qs: List[Dict[str, Any]] = []
        for cat in st["categories"]:
            st_qs.extend(by_cat.get(cat, []))
        ordered.append((st, st_qs))
    return ordered


class DriftSimulationWorker:
    def __init__(
        self,
        api_url: str,
        query_interval: float,
        stage_pause: float,
        top_k: int,
        timeout: float,
        max_cycles: int,
        log_mlflow: bool,
        mlflow_uri: str,
        resume_jsonl: Optional[Path] = None,
    ):
        self.log = setup_logger()
        self.config = load_config()
        self.api_url = api_url.rstrip("/")
        self.query_interval = query_interval
        self.stage_pause = stage_pause
        self.top_k = top_k
        self.timeout = timeout
        self.max_cycles = max_cycles
        self.log_mlflow = log_mlflow
        self.mlflow_uri = mlflow_uri
        self.resume_jsonl = resume_jsonl
        self.detector = Phase3DriftDetector(self.config.get("thresholds", {}))
        self.stop_requested = False
        self.state: Dict[str, Any] = {
            "pid": os.getpid(),
            "status": "starting",
            "cycle": 0,
            "active_stage": None,
            "questions_executed": 0,
            "questions_failed": 0,
            "last_question_id": None,
            "last_updated_utc": None,
        }
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

    def _handle_signal(self, signum: int, _frame: Any) -> None:
        self.log.info("Received signal %s; initiating graceful shutdown...", signum)
        self.stop_requested = True

    def _save_state(self, status_name: str, worker_code: float) -> None:
        self.state["status"] = status_name
        self.state["last_updated_utc"] = datetime.now(timezone.utc).isoformat()
        STATE_FILE.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        try:
            http_json(
                f"{self.api_url}/drift/simulation/record",
                payload={
                    "heartbeat_only": True,
                    "worker_status": worker_code,
                    "active_stage": self.state.get("active_stage"),
                    "cycle_number": self.state.get("cycle", 0),
                },
                timeout=10.0,
            )
        except Exception:
            pass

    def _check_backend_healthy(self) -> bool:
        try:
            code, _, body = http_json(f"{self.api_url}/health", timeout=10.0)
            return code == 200 and isinstance(body, dict) and body.get("status") == "healthy"
        except Exception:
            return False

    def _sleep_interruptible(self, seconds: float) -> None:
        deadline = time.time() + max(0.0, seconds)
        while time.time() < deadline:
            if self.stop_requested or STOP_FILE.exists():
                self.stop_requested = True
                return
            if PAUSE_FILE.exists():
                self._save_state("paused", 2.0)
                while PAUSE_FILE.exists() and not self.stop_requested and not STOP_FILE.exists():
                    time.sleep(2.0)
                if not self.stop_requested:
                    self._save_state("running", 1.0)
            time.sleep(min(2.0, max(0.1, deadline - time.time())))

    def _get_query_embedding(self, query: str) -> Optional[List[float]]:
        try:
            code, _, body = http_json(
                f"{self.api_url}/drift/simulation/embed",
                payload={"query": query},
                timeout=20.0,
            )
            if code == 200 and isinstance(body, dict) and isinstance(body.get("embedding"), list):
                return [float(x) for x in body["embedding"]]
        except Exception as exc:
            self.log.warning("Embedding fetch failed: %s", exc)
        return None

    def _execute_single_question(self, q: Dict[str, Any], stage_id: str, cycle: int) -> Dict[str, Any]:
        # Wait if paused or backend unhealthy
        while PAUSE_FILE.exists() and not self.stop_requested and not STOP_FILE.exists():
            self._save_state("paused", 2.0)
            time.sleep(2.0)

        backoff = float(self.config["scheduling"].get("backoff_initial_seconds", 15))
        backoff_max = float(self.config["scheduling"].get("backoff_max_seconds", 180))
        while not self._check_backend_healthy():
            if self.stop_requested or STOP_FILE.exists():
                self.stop_requested = True
                break
            self.log.warning("Backend unhealthy; pausing synthetic workload for %ss...", backoff)
            self._save_state("backoff_unhealthy", 3.0)
            self._sleep_interruptible(backoff)
            backoff = min(backoff_max, backoff * 1.5)

        self._save_state("running", 1.0)
        qid = q["question_id"]
        req_id = f"p3-c{cycle}-{qid}-{uuid.uuid4().hex[:6]}"
        ts_utc = datetime.now(timezone.utc).isoformat()
        max_retries = int(self.config["scheduling"].get("max_retries_per_question", 2))

        api_code = 0
        resp_headers: Dict[str, str] = {}
        api_body: Any = {}
        t0 = time.time()

        for attempt in range(max_retries + 1):
            api_code, resp_headers, api_body = http_json(
                f"{self.api_url}/query",
                payload={
                    "query": q["query"],
                    "top_k": self.top_k,
                    "include_context": True,
                    "skip_drift_monitoring": True,
                    "traffic_type": "drift_simulation",
                    "is_synthetic": True,
                    "drift_simulation": True,
                    "drift_type": q["category"],
                    "drift_stage": stage_id,
                    "drift_severity": q["severity"],
                    "simulation_cycle": cycle,
                    "question_id": qid,
                },
                headers={"X-Request-ID": req_id},
                timeout=self.timeout,
            )
            if api_code == 200:
                break
            if api_code == 429 and attempt < max_retries:
                wait_s = min(backoff_max, backoff * (1.5 ** attempt))
                self.log.warning("[%s] Backend busy (429); backing off %.1fs (attempt %d/%d)", qid, wait_s, attempt + 1, max_retries)
                self._sleep_interruptible(wait_s)
                continue
            if attempt < max_retries:
                self.log.warning("[%s] HTTP %s; retrying after 10s...", qid, api_code)
                self._sleep_interruptible(10.0)
                continue

        wall_s = round(time.time() - t0, 3)
        embedding = self._get_query_embedding(q["query"])

        if api_code == 200 and isinstance(api_body, dict):
            ev = evaluate_response(q, api_body)
            det = self.detector.observe(
                query=q["query"],
                category=q["category"],
                stage=stage_id,
                embedding=embedding,
                top_retrieval_score=ev["top_retrieval_score"],
                retrieved_chunk_count=ev["retrieved_chunk_count"],
                groundedness=ev["groundedness"],
                is_flagged_ood=ev["flagged_out_of_domain"],
                keyword_recall=ev["keyword_recall"],
            )
            status_label = "success"
            ret_lat = float(api_body.get("retrieval_latency_seconds", 0.0))
            gen_lat = float(api_body.get("generation_latency_seconds", 0.0))
            tot_lat = float(api_body.get("latency_seconds", wall_s))
            record = {
                "timestamp_utc": ts_utc,
                "cycle": cycle,
                "stage": stage_id,
                "question_id": qid,
                "category": q["category"],
                "category_code": q["category_code"],
                "progression_rank": q["progression_rank"],
                "severity": q["severity"],
                "language_group_expected": q["language_group"],
                "language_group_detected": det["detected_language_group"],
                "query": q["query"],
                "expected_behavior": q["expected_behavior"],
                "http_status": 200,
                "request_id": resp_headers.get("x-request-id", req_id),
                "trace_id": resp_headers.get("x-trace-id"),
                "answer": (api_body.get("answer") or "").strip(),
                "retrieved_chunk_count": ev["retrieved_chunk_count"],
                "retrieved_doc_ids": api_body.get("retrieved_doc_ids") or [],
                "top_retrieval_score": ev["top_retrieval_score"],
                "mean_retrieval_score": ev["mean_retrieval_score"],
                "groundedness": ev["groundedness"],
                "citation_precision": ev["citation_precision"],
                "is_grounded_flag": ev["is_grounded_flag"],
                "abstained_or_clarified": ev["abstained_or_clarified"],
                "flagged_out_of_domain": ev["flagged_out_of_domain"],
                "keyword_recall": ev["keyword_recall"],
                "embedding_distance": det["embedding_distance"],
                "query_complexity": det["query_complexity"],
                "input_quality": det["input_quality"],
                "input_quality_failed": det["input_quality_failed"],
                "retrieval_latency_seconds": round(ret_lat, 4),
                "generation_latency_seconds": round(gen_lat, 4),
                "total_latency_seconds": round(tot_lat, 3),
                "validation_status": ev["validation_status"],
                "outcome_note": ev["outcome_note"],
                "detector_scores": det["detector_scores"],
                "detector_severities": det["detector_severities"],
            }
            self.state["questions_executed"] += 1
        else:
            status_label = "failed"
            ret_lat = gen_lat = 0.0
            tot_lat = wall_s
            det = self.detector.observe(
                query=q["query"],
                category=q["category"],
                stage=stage_id,
                embedding=embedding,
                top_retrieval_score=0.0,
                retrieved_chunk_count=0,
                groundedness=0.0,
                is_flagged_ood=False,
                keyword_recall=None,
            )
            record = {
                "timestamp_utc": ts_utc,
                "cycle": cycle,
                "stage": stage_id,
                "question_id": qid,
                "category": q["category"],
                "category_code": q["category_code"],
                "progression_rank": q["progression_rank"],
                "severity": q["severity"],
                "language_group_expected": q["language_group"],
                "language_group_detected": det["detected_language_group"],
                "query": q["query"],
                "expected_behavior": q["expected_behavior"],
                "http_status": api_code,
                "request_id": req_id,
                "trace_id": None,
                "answer": "",
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "top_retrieval_score": 0.0,
                "mean_retrieval_score": 0.0,
                "groundedness": 0.0,
                "citation_precision": None,
                "is_grounded_flag": False,
                "abstained_or_clarified": False,
                "flagged_out_of_domain": False,
                "keyword_recall": None,
                "embedding_distance": det["embedding_distance"],
                "query_complexity": det["query_complexity"],
                "input_quality": det["input_quality"],
                "input_quality_failed": det["input_quality_failed"],
                "retrieval_latency_seconds": 0.0,
                "generation_latency_seconds": 0.0,
                "total_latency_seconds": wall_s,
                "validation_status": "FAIL",
                "outcome_note": f"HTTP {api_code}: {str(api_body)[:160]}",
                "detector_scores": det["detector_scores"],
                "detector_severities": det["detector_severities"],
            }
            self.state["questions_failed"] += 1

        # Push bounded, zero-PII metrics to Azure backend Prometheus registry
        try:
            http_json(
                f"{self.api_url}/drift/simulation/record",
                payload={
                    "heartbeat_only": False,
                    "worker_status": 1.0,
                    "active_stage": stage_id,
                    "cycle_number": cycle,
                    "drift_type": q["category"],
                    "stage": stage_id,
                    "severity": q["severity"],
                    "status": status_label,
                    "total_latency_seconds": tot_lat,
                    "retrieval_latency_seconds": ret_lat,
                    "generation_latency_seconds": gen_lat,
                    "top_retrieval_score": record["top_retrieval_score"],
                    "retrieved_chunk_count": record["retrieved_chunk_count"],
                    "groundedness": record["groundedness"],
                    "flagged_out_of_domain": record["flagged_out_of_domain"],
                    "embedding_distance": det["embedding_distance"],
                    "input_quality_failed": det["input_quality_failed"],
                    "out_of_domain_rate": det["out_of_domain_rate"],
                    "empty_retrieval_rate": det["empty_retrieval_rate"],
                    "category_means": det["category_means"],
                    "language_counts": det["language_counts"],
                    "topic_counts": det["topic_counts"],
                    "detector_scores": det["detector_scores"],
                    "detector_severities": det["detector_severities"],
                    "baseline_vs_current": det["baseline_vs_current"],
                },
                timeout=15.0,
            )
        except Exception as exc:
            self.log.warning("[%s] Prometheus metric push failed: %s", qid, exc)

        self.state["last_question_id"] = qid
        self.state["last_detector_scores"] = det["detector_scores"]
        self.state["last_detector_severities"] = det["detector_severities"]
        self.state["baseline_vs_current"] = det["baseline_vs_current"]
        self.state["concept_drift"] = det["concept_drift"]
        return record

    def _log_cycle_to_mlflow(self, cycle: int, records: List[Dict[str, Any]]) -> Optional[str]:
        if not self.log_mlflow:
            return None
        try:
            import mlflow

            mlflow.set_tracking_uri(self.mlflow_uri)
            mlflow.set_experiment("RVCE_Phase3_Drift_Simulation")
            ok = [r for r in records if r["http_status"] == 200]
            with mlflow.start_run(run_name=f"phase3_96q_cycle_{cycle}") as run:
                mlflow.log_params({
                    "cycle": cycle,
                    "total_questions": len(records),
                    "top_k": self.top_k,
                    "query_interval_seconds": self.query_interval,
                    "stage_pause_seconds": self.stage_pause,
                })
                mlflow.log_metrics({
                    "questions_executed": float(len(records)),
                    "questions_http_200": float(len(ok)),
                    "grounded_claim_rate": round(sum(r["groundedness"] for r in ok) / max(1, len(ok)), 4),
                    "avg_retrieval_similarity": round(sum(r["top_retrieval_score"] for r in ok) / max(1, len(ok)), 4),
                    "avg_total_latency_seconds": round(sum(r["total_latency_seconds"] for r in ok) / max(1, len(ok)), 3),
                    "overall_degradation_index": float(self.state.get("last_detector_scores", {}).get("overall_degradation_index", 0.0)),
                })
                for k, v in (self.state.get("last_detector_scores") or {}).items():
                    mlflow.log_metric(f"drift_{k}", float(v))
                return run.info.run_id
        except Exception as exc:
            self.log.warning("MLflow logging skipped/failed: %s", exc)
            return None

    def run(self, one_cycle: bool = False) -> Dict[str, Any]:
        if STOP_FILE.exists():
            STOP_FILE.unlink()
        ordered_stages = load_ordered_stages_and_questions(self.config)

        resumed_records: Dict[str, Dict[str, Any]] = {}
        if self.resume_jsonl and self.resume_jsonl.exists():
            for line in self.resume_jsonl.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("http_status") == 200 and rec.get("answer"):
                    resumed_records[rec["question_id"]] = rec
            self.log.info("Loaded %d completed records from %s for resume", len(resumed_records), self.resume_jsonl)

        cycle = 0
        last_summary: Dict[str, Any] = {}
        while not self.stop_requested and not STOP_FILE.exists():
            cycle += 1
            self.state["cycle"] = cycle
            cycle_records: List[Dict[str, Any]] = []
            if one_cycle and not resumed_records and RESULTS_JSONL.exists():
                RESULTS_JSONL.unlink()

            self.log.info("=== Starting Phase 3 Drift Simulation Cycle %d (one_cycle=%s) ===", cycle, one_cycle)
            for s_idx, (stage_cfg, stage_qs) in enumerate(ordered_stages):
                if self.stop_requested or STOP_FILE.exists():
                    break
                stage_id = stage_cfg["id"]
                self.state["active_stage"] = stage_id
                self._save_state("running", 1.0)
                self.log.info("--- Entering %s (%d questions) ---", stage_cfg["label"], len(stage_qs))

                for q_idx, q in enumerate(stage_qs):
                    if self.stop_requested or STOP_FILE.exists():
                        break
                    qid = q["question_id"]
                    if one_cycle and qid in resumed_records:
                        rec = resumed_records[qid]
                        # Replay detector state from resumed record so metrics stay exact
                        emb = self._get_query_embedding(q["query"])
                        det = self.detector.observe(
                            query=q["query"],
                            category=q["category"],
                            stage=stage_id,
                            embedding=emb,
                            top_retrieval_score=rec["top_retrieval_score"],
                            retrieved_chunk_count=rec["retrieved_chunk_count"],
                            groundedness=rec["groundedness"],
                            is_flagged_ood=rec["flagged_out_of_domain"],
                            keyword_recall=rec.get("keyword_recall"),
                        )
                        rec["detector_scores"] = det["detector_scores"]
                        rec["detector_severities"] = det["detector_severities"]
                        cycle_records.append(rec)
                        self.state["questions_executed"] += 1
                        self.log.info("[%s] RESUMED (%s) | ret=%.4f | g=%.2f | lat=%.1fs", qid, q["category"], rec["top_retrieval_score"], rec["groundedness"], rec["total_latency_seconds"])
                        continue

                    rec = self._execute_single_question(q, stage_id, cycle)
                    cycle_records.append(rec)
                    with RESULTS_JSONL.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    self.log.info(
                        "[c%d|%s] %s (%s/%s) | HTTP %s | ret=%d (%.4f) | g=%.2f | emb_d=%.3f | lat=%.1fs | %s | trace=%s",
                        cycle, stage_id, qid, q["category"], q["severity"],
                        rec["http_status"], rec["retrieved_chunk_count"], rec["top_retrieval_score"],
                        rec["groundedness"], rec["embedding_distance"], rec["total_latency_seconds"],
                        rec["validation_status"], rec.get("trace_id"),
                    )

                    if q_idx < len(stage_qs) - 1 and self.query_interval > 0:
                        self._sleep_interruptible(self.query_interval)

                if s_idx < len(ordered_stages) - 1 and self.stage_pause > 0 and not self.stop_requested:
                    self.log.info("Stage %s completed; pausing %.0fs before next stage...", stage_id, self.stage_pause)
                    self._sleep_interruptible(self.stage_pause)

            mlflow_run_id = self._log_cycle_to_mlflow(cycle, cycle_records)
            last_summary = {
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                "cycle": cycle,
                "total_questions": len(cycle_records),
                "http_200_count": sum(1 for r in cycle_records if r["http_status"] == 200),
                "failed_count": sum(1 for r in cycle_records if r["http_status"] != 200),
                "mlflow_run_id": mlflow_run_id,
                "detector_scores": self.state.get("last_detector_scores"),
                "detector_severities": self.state.get("last_detector_severities"),
                "baseline_vs_current": self.state.get("baseline_vs_current"),
                "concept_drift": self.state.get("concept_drift"),
            }
            SUMMARY_JSON.write_text(json.dumps(last_summary, indent=2), encoding="utf-8")
            self.log.info("=== Completed Cycle %d: %d/%d HTTP 200 (MLflow=%s) ===", cycle, last_summary["http_200_count"], last_summary["total_questions"], mlflow_run_id)

            if one_cycle or (self.max_cycles > 0 and cycle >= self.max_cycles):
                break
            if self.stage_pause > 0:
                self._sleep_interruptible(self.stage_pause)

        self._save_state("stopped", 0.0)
        return last_summary


def main() -> None:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Phase 3 Continuous RAG Drift Simulation Worker")
    parser.add_argument("--mode", choices=["one-cycle", "continuous", "pause", "resume", "stop", "status"], default="one-cycle")
    parser.add_argument("--api-url", default=cfg["backend"]["api_url"])
    parser.add_argument("--mlflow-uri", default=cfg["backend"]["mlflow_uri"])
    parser.add_argument("--top-k", type=int, default=int(cfg["backend"]["top_k"]))
    parser.add_argument("--timeout", type=float, default=float(cfg["backend"]["request_timeout_seconds"]))
    parser.add_argument("--query-interval", type=float, default=float(cfg["scheduling"]["query_interval_seconds"]))
    parser.add_argument("--stage-pause", type=float, default=float(cfg["scheduling"]["stage_pause_seconds"]))
    parser.add_argument("--max-cycles", type=int, default=int(cfg["scheduling"]["max_cycles"]))
    parser.add_argument("--skip-mlflow", action="store_true")
    parser.add_argument("--resume-from", default=None)
    args = parser.parse_args()

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if args.mode == "pause":
        PAUSE_FILE.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        print(f"Paused drift worker ({PAUSE_FILE})")
        return
    if args.mode == "resume":
        if PAUSE_FILE.exists():
            PAUSE_FILE.unlink()
        print("Resumed drift worker")
        return
    if args.mode == "stop":
        STOP_FILE.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        print(f"Signaled graceful stop ({STOP_FILE})")
        return
    if args.mode == "status":
        print(STATE_FILE.read_text(encoding="utf-8") if STATE_FILE.exists() else json.dumps({"status": "no_state_file"}))
        return

    lock_fh = acquire_single_instance_lock()
    try:
        worker = DriftSimulationWorker(
            api_url=args.api_url,
            query_interval=args.query_interval,
            stage_pause=args.stage_pause,
            top_k=args.top_k,
            timeout=args.timeout,
            max_cycles=args.max_cycles,
            log_mlflow=not args.skip_mlflow,
            mlflow_uri=args.mlflow_uri,
            resume_jsonl=Path(args.resume_from) if args.resume_from else None,
        )
        summary = worker.run(one_cycle=(args.mode == "one-cycle"))
        print(json.dumps(summary, indent=2))
    finally:
        try:
            lock_fh.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
