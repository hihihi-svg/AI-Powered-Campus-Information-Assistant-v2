"""Controlled 3-Phase River Online Drift Detection Pipeline.

Processes campus queries through the real live FastAPI hybrid RAG retrieval
endpoint (`POST /retrieve`) and feeds extracted privacy-preserving numerical
features into the existing River ADWIN & KSWIN detectors (`RiverDriftMonitor`).

Phases:
  1. Phase A — Baseline (`data/drift/baseline_queries.csv`, 40 verified questions)
  2. Phase B — Normal Replay (`data/drift/normal_replay_queries.csv`, 40 verified questions)
  3. Phase C — Controlled Drift Simulation (`data/drift/shifted_queries.csv`, 40 synthetic shifted queries)

Design guarantees:
  - Uses an isolated RiverDriftMonitor state directory (`results/drift/river_state`)
    so evaluation batches never contaminate live production drift telemetry.
  - Reports honest statistical outcomes from River ADWIN & KSWIN without forcing
    or fabricating drift detections.
  - Preserves historical batch outputs under `results/drift/batch_<timestamp>/`
    while updating top-level `results/drift/drift_observations.csv`,
    `results/drift/drift_summary.json`, and `results/drift/drift_report.md`.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

from src.monitoring.drift.detector import RiverDriftMonitor
from src.monitoring.drift.features import extract_query_features
from src.monitoring.drift.persistence import DriftPersistenceManager

DRIFT_DATA_DIR = Path("data/drift")
DRIFT_RESULTS_DIR = Path("results/drift")

PHASE_FILES = {
    "baseline": DRIFT_DATA_DIR / "baseline_queries.csv",
    "normal_replay": DRIFT_DATA_DIR / "normal_replay_queries.csv",
    "drift_simulation": DRIFT_DATA_DIR / "shifted_queries.csv",
}


def _http_post_json(url: str, payload: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib_request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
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
        f"- **Batch ID:** `{summary['drift_batch_id']}`",
        f"- **Timestamp (UTC):** `{summary['completed_at_utc']}`",
        f"- **Dataset Version:** `{summary['dataset_version']}`",
        f"- **API Endpoint Used:** `{summary['api_url']}/retrieve` (Live Qdrant + BM25 + Exact Entity + RRF)",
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

    lines.extend(["", "## Detected Drift Events (Unmodified River ADWIN / KSWIN)", ""])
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
            "## Detector Final State",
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
            "- **Baseline (Phase A)** established initial statistical distributions using the 40 verified campus benchmark questions.",
            "- **Normal Replay (Phase B)** replayed the exact same 40 verified questions to check stability under repeated normal traffic.",
            "- **Controlled Drift Simulation (Phase C)** submitted 40 clearly labelled synthetic multi-part campus queries (`is_synthetic=true`) within the RVCE domain.",
            "- River ADWIN and KSWIN detectors ran unmodified on live retrieval features; no drift alerts were artificially forced or suppressed.",
            "- Isolated detector state prevented benchmark/simulation batches from contaminating live production drift telemetry.",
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
) -> dict[str, Any]:
    """Executes the controlled River drift pipeline across requested phases."""
    selected_phases = phases or ["baseline", "normal_replay", "drift_simulation"]
    for ph in selected_phases:
        if ph not in PHASE_FILES:
            raise ValueError(f"Unknown phase {ph!r}. Choose from {list(PHASE_FILES.keys())}")

    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    drift_batch_id = f"batch_{ts_slug}"
    batch_dir = results_dir / drift_batch_id
    state_dir = results_dir / "river_state"
    batch_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    # Fresh isolated monitor for full 3-phase run; reuse state if running incremental single phases
    if reset_isolated_state and "baseline" in selected_phases:
        for fname in ("drift_state.json", "drift_events.jsonl"):
            fpath = state_dir / fname
            if fpath.exists():
                fpath.unlink()

    persistence = DriftPersistenceManager(storage_dir=state_dir)
    monitor = RiverDriftMonitor(persistence_manager=persistence, environment="simulated")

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
                ret_resp = _http_post_json(
                    f"{api_url.rstrip('/')}/retrieve",
                    {
                        "query": query_text,
                        "top_k": top_k,
                        "include_context": True,
                        "traffic_type": traffic_type,
                        "is_synthetic": is_synthetic,
                    },
                    timeout=60.0,
                )
                ret_latency = float(ret_resp.get("retrieval_latency_seconds", time.time() - t0))
                chunks = ret_resp.get("chunks", [])
            except Exception as exc:
                errors += 1
                raise RuntimeError(f"Live retrieval failed at {phase_name}/{query_id}: {exc}") from exc

            # Extract exact privacy-preserving numerical features using production extractor
            features = extract_query_features(
                query=query_text,
                retrieved_contexts=chunks,
                timings={
                    "retrieval_latency_seconds": ret_latency,
                    "context_assembly_latency_seconds": 0.0,
                    "llm_generation_latency_seconds": 0.0,
                    "total_query_latency_seconds": ret_latency,
                },
            )

            # Observe in isolated River monitor (is_simulated=True marks Prometheus environment='simulated' cleanly)
            triggered = monitor.observe(features, is_simulated=True)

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

            char_lens.append(float(features["query_char_len"]))
            word_lens.append(float(features["query_word_len"]))
            entity_counts.append(float(features["entity_count"]))
            keyword_counts.append(float(features["keyword_count"]))
            chunk_counts.append(float(features["retrieved_chunks_count"]))
            latencies.append(float(ret_latency))
            category_indices.append(float(features["category_index"]))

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
                    "query_char_len": features["query_char_len"],
                    "query_word_len": features["query_word_len"],
                    "retrieved_chunks_count": features["retrieved_chunks_count"],
                    "entity_count": features["entity_count"],
                    "keyword_count": features["keyword_count"],
                    "category_index": features["category_index"],
                    "retrieval_latency_seconds": round(ret_latency, 4),
                    "drift_triggered": "true" if triggered else "false",
                    "triggered_features": "; ".join(triggered_feats),
                    "triggered_detectors": "; ".join(triggered_dets),
                }
            )

        # Save baseline snapshot right after Phase A finishes
        if phase_name == "baseline":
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
                "detector_state_after_baseline": monitor.get_status()["features"],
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

    final_status = monitor.get_status()
    adwin_obs = sum(
        int(f["observations"]) for f in final_status["features"].values() if f["detector"] == "ADWIN"
    )
    kswin_obs = sum(
        int(f["observations"]) for f in final_status["features"].values() if f["detector"] == "KSWIN"
    )

    existing_batches = [p for p in results_dir.glob("batch_*") if p.is_dir()]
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
        "final_detector_state": final_status["features"],
    }

    # Write CSV, JSON, Markdown to timestamped archive AND top-level results/drift/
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

    # Copy to top-level latest pointers (preserving all batch_* archives)
    shutil.copy2(batch_csv, results_dir / "drift_observations.csv")
    shutil.copy2(batch_json, results_dir / "drift_summary.json")
    shutil.copy2(batch_md, results_dir / "drift_report.md")

    return summary
