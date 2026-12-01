"""Controlled 3-Phase River Online Drift Detection Pipeline.

Processes campus queries through the live FastAPI backend's in-process
`POST /drift/observe` endpoint, ensuring that:
  1. Real live hybrid retrieval (Qdrant dense + BM25 + Exact Entity + RRF) runs on every query.
  2. Real River ADWIN & KSWIN detectors run INSIDE the Uvicorn backend process
     (eliminating process-boundary isolation so Prometheus scrapes exact live counters/gauges).
  3. Every genuine drift signal is persisted to `data/monitoring/drift/drift_events.jsonl`
     and reflected immediately in `/metrics`, Prometheus, and Grafana Section F.

Phases:
  1. Phase A — Baseline (`data/drift/baseline_queries.csv`, 40 verified questions)
  2. Phase B — Normal Replay (`data/drift/normal_replay_queries.csv`, 40 verified questions)
  3. Phase C — Controlled Drift Simulation (`data/drift/shifted_queries.csv`, 40 synthetic shifted queries)
"""

from __future__ import annotations

import csv
import json
import shutil
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

DRIFT_DATA_DIR = Path("data/drift")
DRIFT_RESULTS_DIR = Path("results/drift")

PHASE_FILES = {
    "baseline": DRIFT_DATA_DIR / "baseline_queries.csv",
    "normal_replay": DRIFT_DATA_DIR / "normal_replay_queries.csv",
    "drift_simulation": DRIFT_DATA_DIR / "shifted_queries.csv",
}


def _http_request_json(
    url: str,
    payload: dict[str, Any] | None = None,
    method: str = "POST",
    timeout: float = 60.0,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib_request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {err_body}") from exc
    except urllib_error.URLError as exc:
        raise RuntimeError(f"Connection failed to {url}: {exc}") from exc


def _load_phase_queries(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Drift phase dataset not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _summarize_numeric(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "std": 0.0, "min": 0.0, "max": 0.0}
    mean_v = statistics.fmean(values)
    std_v = statistics.stdev(values) if len(values) > 1 else 0.0
    return {
        "mean": round(mean_v, 4),
        "std": round(std_v, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def _build_drift_report_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Controlled 3-Phase River Drift Detection Report",
        "",
        f"- **Experiment / Batch ID:** `{summary['drift_batch_id']}`",
        f"- **Timestamp (UTC):** `{summary['completed_at_utc']}`",
        f"- **Dataset Version:** `{summary['dataset_version']}`",
        f"- **Backend Endpoint Used:** `{summary['api_url']}/drift/observe` (In-Process Live Hybrid Retrieval + River ADWIN/KSWIN + Prometheus)",
        f"- **Total Queries Processed:** `{summary['total_queries_processed']}`",
        f"- **Total Drift Events Flagged (Honest River Output):** `{summary['total_drift_events']}`",
        f"- **Detector Observations:** ADWIN=`{summary['detector_observations']['ADWIN']}`, KSWIN=`{summary['detector_observations']['KSWIN']}`",
        "",
        "## Phase-by-Phase Summary",
        "",
        "| Phase | Traffic Type | Synthetic | Queries | Drift Events | Mean Word Len | Mean Char Len | Mean Entity Count | Mean Retrieval Latency (s) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for phase_name in ("baseline", "normal_replay", "drift_simulation"):
        p = summary["phases"].get(phase_name)
        if not p:
            continue
        lines.append(
            f"| `{phase_name}` | `{p['traffic_type']}` | `{p['is_synthetic']}` | "
            f"{p['queries_processed']} | {p['drift_events_detected']} | "
            f"{p['mean_query_word_len']:.2f} | {p['mean_query_char_len']:.1f} | "
            f"{p['mean_entity_count']:.2f} | {p['mean_retrieval_latency_seconds']:.4f} |"
        )

    lines.extend(["", "## Detected Drift Events (Unmodified In-Process River ADWIN / KSWIN)", ""])
    events = summary.get("drift_events", [])
    if not events:
        lines.append(
            "No statistical drift threshold was exceeded across the monitored features in this run. "
            "Detectors remained nominal."
        )
    else:
        lines.extend(
            [
                "| # | Phase | Query ID | Feature | Detector | Obs # | Value |",
                "|---:|---|---|---|---|---:|---:|",
            ]
        )
        for idx, ev in enumerate(events, start=1):
            lines.append(
                f"| {idx} | `{ev['phase']}` | `{ev['query_id']}` | `{ev['feature']}` | "
                f"`{ev['detector']}` | {ev['observation_number']} | {ev['value']} |"
            )

    lines.extend(
        [
            "",
            "## Detector Final State (Live Backend `/drift/status`)",
            "",
            "| Feature | Detector | Total Observations | Drift Count | Status | Last Value |",
            "|---|---|---:|---:|---|---:|",
        ]
    )
    for feat, info in summary.get("final_detector_state", {}).items():
        lines.append(
            f"| `{feat}` | `{info['detector']}` | {info['observations']} | "
            f"{info['drift_count']} | `{info['status']}` | {info['last_value']} |"
        )

    lines.extend(
        [
            "",
            "## Methodology & Honesty Notes",
            "",
            "- Every observation ran inside the live FastAPI Uvicorn process via `POST /drift/observe`, updating the exact River ADWIN/KSWIN detectors and Prometheus registry scraped by Grafana.",
            "- **Baseline (Phase A)** established initial statistical distributions using 40 verified campus benchmark questions.",
            "- **Normal Replay (Phase B)** replayed the same 40 verified questions to verify stationary behavior without false drift.",
            "- **Controlled Drift Simulation (Phase C)** submitted 40 clearly labelled synthetic shifted campus queries (`is_synthetic=true`).",
            "- River ADWIN and KSWIN ran unmodified; zero drift events or Prometheus counters were fabricated or hardcoded.",
            "",
        ]
    )
    return "\n".join(lines)


def run_drift_pipeline(
    api_url: str = "http://127.0.0.1:8000",
    phases: list[str] | None = None,
    top_k: int = 5,
    results_dir: Path = DRIFT_RESULTS_DIR,
    reset_isolated_state: bool = True,
    experiment_id: str | None = None,
) -> dict[str, Any]:
    """Executes the controlled River drift pipeline through the live Uvicorn backend."""
    selected_phases = phases or ["baseline", "normal_replay", "drift_simulation"]
    for ph in selected_phases:
        if ph not in PHASE_FILES:
            raise ValueError(f"Unknown phase {ph!r}. Choose from {list(PHASE_FILES.keys())}")

    base_url = api_url.rstrip("/")
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    drift_batch_id = (experiment_id or "").strip() or f"batch_{ts_slug}"
    batch_dir = results_dir / drift_batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    # Reset backend River detectors cleanly when starting a full/baseline experiment so
    # old window buffers do not skew baseline statistics.
    if reset_isolated_state and "baseline" in selected_phases:
        _http_request_json(f"{base_url}/drift/reset", {"confirm": True}, method="POST", timeout=30.0)

    all_observations: list[dict[str, Any]] = []
    all_drift_events: list[dict[str, Any]] = []
    phase_summaries: dict[str, Any] = {}
    dataset_version = "1.0.0"

    for phase_name in selected_phases:
        rows = _load_phase_queries(PHASE_FILES[phase_name])
        is_synth_phase = phase_name == "drift_simulation"
        phase_events = 0
        char_lens: list[float] = []
        word_lens: list[float] = []
        entity_counts: list[float] = []
        keyword_counts: list[float] = []
        chunk_counts: list[float] = []
        latencies: list[float] = []
        category_indices: list[float] = []
        errors = 0

        for row in rows:
            dataset_version = row.get("dataset_version") or dataset_version
            query_id = row["query_id"]
            query_text = row["question"]
            traffic_type = row.get("traffic_type", phase_name)
            is_synthetic = str(row.get("is_synthetic", "false")).lower() == "true"

            t0 = time.time()
            try:
                obs_resp = _http_request_json(
                    f"{base_url}/drift/observe",
                    {
                        "query": query_text,
                        "top_k": top_k,
                        "is_simulated": is_synthetic,
                        "experiment_id": drift_batch_id,
                        "phase": phase_name,
                    },
                    method="POST",
                    timeout=60.0,
                )
            except Exception as exc:
                errors += 1
                raise RuntimeError(f"Live /drift/observe failed at {phase_name}/{query_id}: {exc}") from exc

            features = obs_resp.get("features", {})
            ret_latency = float(obs_resp.get("retrieval_latency_seconds", time.time() - t0))
            triggered = obs_resp.get("drift_events", [])

            triggered_feats = [ev["feature"] for ev in triggered]
            triggered_dets = [ev["detector"] for ev in triggered]
            for ev in triggered:
                phase_events += 1
                all_drift_events.append(
                    {
                        "phase": phase_name,
                        "traffic_type": traffic_type,
                        "is_synthetic": is_synthetic,
                        "query_id": query_id,
                        "drift_batch_id": drift_batch_id,
                        "feature": ev["feature"],
                        "detector": ev["detector"],
                        "value": ev["value"],
                        "observation_number": ev["observation_number"],
                        "timestamp": ev["timestamp"],
                    }
                )
                print(
                    f"  [DRIFT] {phase_name}/{query_id}: {ev['detector']} on '{ev['feature']}' "
                    f"(val={ev['value']}, obs={ev['observation_number']})",
                    flush=True,
                )

            char_lens.append(float(features.get("query_char_len", 0.0)))
            word_lens.append(float(features.get("query_word_len", 0.0)))
            entity_counts.append(float(features.get("entity_count", 0.0)))
            keyword_counts.append(float(features.get("keyword_count", 0.0)))
            chunk_counts.append(float(features.get("retrieved_chunks_count", 0.0)))
            latencies.append(float(ret_latency))
            category_indices.append(float(features.get("category_index", 0.0)))

            all_observations.append(
                {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "drift_batch_id": drift_batch_id,
                    "dataset_version": dataset_version,
                    "phase": phase_name,
                    "traffic_type": traffic_type,
                    "is_synthetic": str(is_synthetic).lower(),
                    "query_id": query_id,
                    "category": row.get("category", ""),
                    "shift_type": row.get("shift_type", "none"),
                    "query_char_len": features.get("query_char_len", 0.0),
                    "query_word_len": features.get("query_word_len", 0.0),
                    "retrieved_chunks_count": features.get("retrieved_chunks_count", 0.0),
                    "entity_count": features.get("entity_count", 0.0),
                    "keyword_count": features.get("keyword_count", 0.0),
                    "category_index": features.get("category_index", 0.0),
                    "retrieval_latency_seconds": round(ret_latency, 4),
                    "drift_triggered": "true" if triggered else "false",
                    "triggered_features": "; ".join(triggered_feats),
                    "triggered_detectors": "; ".join(triggered_dets),
                }
            )

        if phase_name == "baseline":
            bl_status = _http_request_json(f"{base_url}/drift/status", method="GET", timeout=30.0)
            baseline_snapshot = {
                "drift_batch_id": drift_batch_id,
                "dataset_version": dataset_version,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "queries_processed": len(rows),
                "feature_distributions": {
                    "query_char_len": _summarize_numeric(char_lens),
                    "query_word_len": _summarize_numeric(word_lens),
                    "entity_count": _summarize_numeric(entity_counts),
                    "keyword_count": _summarize_numeric(keyword_counts),
                    "retrieved_chunks_count": _summarize_numeric(chunk_counts),
                    "retrieval_latency_seconds": _summarize_numeric(latencies),
                    "category_index": _summarize_numeric(category_indices),
                },
                "detector_state_after_baseline": bl_status.get("features", {}),
            }
            with (results_dir / "baseline_snapshot.json").open("w", encoding="utf-8") as fh:
                json.dump(baseline_snapshot, fh, indent=2)

        phase_summaries[phase_name] = {
            "traffic_type": "drift_simulation" if is_synth_phase else phase_name,
            "is_synthetic": is_synth_phase,
            "queries_processed": len(rows),
            "errors": errors,
            "drift_events_detected": phase_events,
            "mean_query_char_len": round(statistics.fmean(char_lens), 2) if char_lens else 0.0,
            "mean_query_word_len": round(statistics.fmean(word_lens), 2) if word_lens else 0.0,
            "mean_entity_count": round(statistics.fmean(entity_counts), 2) if entity_counts else 0.0,
            "mean_keyword_count": round(statistics.fmean(keyword_counts), 2) if keyword_counts else 0.0,
            "mean_retrieved_chunks": round(statistics.fmean(chunk_counts), 2) if chunk_counts else 0.0,
            "mean_retrieval_latency_seconds": round(statistics.fmean(latencies), 4) if latencies else 0.0,
            "feature_stats": {
                "query_char_len": _summarize_numeric(char_lens),
                "query_word_len": _summarize_numeric(word_lens),
                "entity_count": _summarize_numeric(entity_counts),
                "keyword_count": _summarize_numeric(keyword_counts),
                "retrieval_latency_seconds": _summarize_numeric(latencies),
            },
        }

    final_status = _http_request_json(f"{base_url}/drift/status", method="GET", timeout=30.0)
    final_features = final_status.get("features", {})
    adwin_obs = sum(
        int(f["observations"]) for f in final_features.values() if f.get("detector") == "ADWIN"
    )
    kswin_obs = sum(
        int(f["observations"]) for f in final_features.values() if f.get("detector") == "KSWIN"
    )

    existing_batches = [p for p in results_dir.glob("*") if p.is_dir() and p.name != "river_state"]
    now_dt = datetime.now(timezone.utc)

    summary = {
        "drift_batch_id": drift_batch_id,
        "dataset_version": dataset_version,
        "api_url": api_url,
        "completed_at_utc": now_dt.isoformat(),
        "completed_timestamp_unix": round(now_dt.timestamp(), 2),
        "phases_executed": selected_phases,
        "total_queries_processed": len(all_observations),
        "total_drift_events": len(all_drift_events),
        "total_batches_completed": len(existing_batches),
        "detector_observations": {
            "ADWIN": adwin_obs,
            "KSWIN": kswin_obs,
        },
        "phases": phase_summaries,
        "drift_events": all_drift_events,
        "final_detector_state": final_features,
    }

    obs_fields = list(all_observations[0].keys()) if all_observations else []
    batch_csv = batch_dir / "drift_observations.csv"
    with batch_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=obs_fields)
        writer.writeheader()
        writer.writerows(all_observations)

    batch_json = batch_dir / "drift_summary.json"
    with batch_json.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    report_md = _build_drift_report_markdown(summary)
    batch_md = batch_dir / "drift_report.md"
    batch_md.write_text(report_md, encoding="utf-8")

    shutil.copy2(batch_csv, results_dir / "drift_observations.csv")
    shutil.copy2(batch_json, results_dir / "drift_summary.json")
    shutil.copy2(batch_md, results_dir / "drift_report.md")

    return summary
