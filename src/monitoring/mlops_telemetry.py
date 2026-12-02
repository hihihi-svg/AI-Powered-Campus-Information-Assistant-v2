"""
Lightweight, Failure-Isolated MLOps Pipeline Telemetry Collector.

Reads local persisted evaluation, DVC, benchmark, and drift artifacts
already mounted inside the backend container to populate Prometheus gauges
for Grafana Sections F, G, and H.

Design guarantees:
  - Throttled refresh (default every 60 seconds; DeepEval & benchmark/drift live) to keep /metrics scrapes < 10ms.
  - Thread-safe with non-blocking failure isolation (never breaks /metrics or /query).
  - Zero external API calls; purely local file reads from bind-mounted directories.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from src.monitoring.metrics import (
    RAG_DEEPEVAL_OVERALL_SCORE,
    RAG_DEEPEVAL_METRIC_SCORE,
    RAG_DEEPEVAL_METRIC_PASS_RATE,
    RAG_DEEPEVAL_CASES_EVALUATED,
    RAG_DEEPEVAL_RUNS_TOTAL,
    RAG_DEEPEVAL_LAST_DURATION_SECONDS,
    RAG_DEEPEVAL_CASES_PASSED,
    RAG_DEEPEVAL_CASES_FAILED,
    RAG_DEEPEVAL_JUDGE_IS_REAL,
    RAG_DEEPEVAL_SAMPLE_SUFFICIENT,
    RAG_DEEPEVAL_METRIC_THRESHOLD,
    RAG_DEEPEVAL_METRIC_PASSED_CASES,
    RAG_DEEPEVAL_METRIC_FAILED_CASES,
    RAG_DEEPEVAL_LAST_RUN_TIMESTAMP_SECONDS,
    RAG_DEEPEVAL_FAILED_WITH_TRACE_COUNT,
    RAG_DATA_QDRANT_POINTS,
    RAG_DATA_CANONICAL_DOCUMENTS,
    RAG_DATA_CHUNKS_TOTAL,
    RAG_DATA_EMBEDDING_CACHE_VECTORS,
    RAG_DATA_SCHEMA_VALIDATION_RATE,
    RAG_DATA_CHUNKS_BY_SOURCE,
    RAG_MODEL_ARTIFACT_SIZE_BYTES,
    BENCHMARK_QUESTIONS_TOTAL,
    BENCHMARK_QUESTIONS_COMPLETED_TOTAL,
    BENCHMARK_EVALUATION_FAILURES_TOTAL,
    BENCHMARK_AVERAGE_CORRECTNESS,
    BENCHMARK_AVERAGE_FAITHFULNESS,
    BENCHMARK_AVERAGE_RETRIEVAL_LATENCY_SECONDS,
    BENCHMARK_AVERAGE_GENERATION_LATENCY_SECONDS,
    BENCHMARK_RETRIEVAL_HIT_RATE,
    BENCHMARK_LAST_RUN_TIMESTAMP_SECONDS,
    BENCHMARK_HISTORICAL_RUNS_TOTAL,
    DRIFT_QUERIES_PROCESSED_TOTAL,
    DRIFT_EVENTS_TOTAL,
    DRIFT_DETECTOR_OBSERVATIONS_TOTAL,
    DRIFT_SIMULATION_BATCHES_TOTAL,
    DRIFT_PHASE_MEAN_QUERY_WORDS,
    DRIFT_PHASE_MEAN_RETRIEVAL_LATENCY_SECONDS,
)

logger = logging.getLogger("mlops_telemetry")

_LOCK = threading.Lock()
_LAST_REFRESH_TS: float = 0.0
_REFRESH_INTERVAL_SECONDS: float = 60.0


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _collect_deepeval_metrics(root: Path) -> None:
    """Section G: Model Evaluation & Validation (DeepEval)."""
    eval_dir = root / "data" / "evaluation" / "deepeval"
    if not eval_dir.exists():
        return

    run_files = list(eval_dir.glob("eval_run_*.json"))
    RAG_DEEPEVAL_RUNS_TOTAL.set(len(run_files))

    latest_file = eval_dir / "latest_eval_run.json"
    data = _load_json(latest_file)
    if not isinstance(data, dict):
        return

    overall = data.get("overall_mean_score")
    if overall is not None:
        RAG_DEEPEVAL_OVERALL_SCORE.set(float(overall))

    cases = data.get("total_cases_evaluated")
    cases_int = int(cases) if cases is not None else 0
    if cases is not None:
        RAG_DEEPEVAL_CASES_EVALUATED.set(float(cases_int))

    test_cases = data.get("test_cases") or []
    if "cases_passed" in data:
        passed_total = int(data["cases_passed"])
    else:
        passed_total = sum(1 for tc in test_cases if tc.get("all_passed"))
    if "cases_failed" in data:
        failed_total = int(data["cases_failed"])
    else:
        failed_total = max(0, cases_int - passed_total)

    RAG_DEEPEVAL_CASES_PASSED.set(float(passed_total))
    RAG_DEEPEVAL_CASES_FAILED.set(float(failed_total))

    judge_model_str = str(data.get("judge_model") or "").lower()
    cfg_provider = str((data.get("config") or {}).get("judge_provider") or "").lower()
    is_mock = bool(data.get("is_mock_judge")) or judge_model_str.startswith("mock:") or cfg_provider == "mock"
    RAG_DEEPEVAL_JUDGE_IS_REAL.set(0.0 if is_mock else 1.0)

    min_cases = int(data.get("min_sufficient_cases") or (data.get("config") or {}).get("min_sufficient_cases") or 8)
    RAG_DEEPEVAL_SAMPLE_SUFFICIENT.set(1.0 if cases_int >= min_cases else 0.0)

    failed_traces = data.get("failed_case_traces")
    if isinstance(failed_traces, list):
        traced_failed = sum(1 for item in failed_traces if item.get("langsmith_trace_id"))
    else:
        traced_failed = sum(
            1 for tc in test_cases if (not tc.get("all_passed")) and tc.get("langsmith_trace_id")
        )
    RAG_DEEPEVAL_FAILED_WITH_TRACE_COUNT.set(float(traced_failed))

    ts_str = data.get("timestamp")
    if isinstance(ts_str, str) and ts_str:
        try:
            dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            RAG_DEEPEVAL_LAST_RUN_TIMESTAMP_SECONDS.set(dt.timestamp())
        except Exception:
            RAG_DEEPEVAL_LAST_RUN_TIMESTAMP_SECONDS.set(latest_file.stat().st_mtime)
    else:
        RAG_DEEPEVAL_LAST_RUN_TIMESTAMP_SECONDS.set(latest_file.stat().st_mtime)

    duration = data.get("total_duration_seconds")
    if duration is not None:
        RAG_DEEPEVAL_LAST_DURATION_SECONDS.set(float(duration))

    cfg_thresholds = (data.get("config") or {}).get("thresholds") or {}
    aggregates = data.get("aggregates", {})
    if isinstance(aggregates, dict):
        for metric_name, stats in aggregates.items():
            if not isinstance(stats, dict):
                continue
            mean_score = stats.get("mean_score")
            pass_rate = stats.get("pass_rate")
            thr = stats.get("threshold", cfg_thresholds.get(metric_name, 0.70))
            if thr is not None:
                RAG_DEEPEVAL_METRIC_THRESHOLD.labels(metric=metric_name).set(float(thr))
            if mean_score is not None:
                RAG_DEEPEVAL_METRIC_SCORE.labels(metric=metric_name).set(float(mean_score))
            if pass_rate is not None:
                RAG_DEEPEVAL_METRIC_PASS_RATE.labels(metric=metric_name).set(float(pass_rate))
            p_cnt = stats.get("passed_count")
            e_cnt = stats.get("evaluated_count")
            f_cnt = stats.get("failed_count")
            if p_cnt is not None:
                RAG_DEEPEVAL_METRIC_PASSED_CASES.labels(metric=metric_name).set(float(p_cnt))
            if f_cnt is not None:
                RAG_DEEPEVAL_METRIC_FAILED_CASES.labels(metric=metric_name).set(float(f_cnt))
            elif p_cnt is not None and e_cnt is not None:
                RAG_DEEPEVAL_METRIC_FAILED_CASES.labels(metric=metric_name).set(float(max(0, int(e_cnt) - int(p_cnt))))


def _collect_data_and_model_metrics(root: Path) -> None:
    """Section H: Data Ingestion, Processing & Versioning."""
    reports_dir = root / "data" / "reports"

    dvc_data = _load_json(reports_dir / "dvc_metrics.json")
    if isinstance(dvc_data, dict):
        pipeline = dvc_data.get("pipeline", {})
        if "qdrant_points" in pipeline:
            RAG_DATA_QDRANT_POINTS.set(float(pipeline["qdrant_points"]))
        if "canonical_documents" in pipeline:
            RAG_DATA_CANONICAL_DOCUMENTS.set(float(pipeline["canonical_documents"]))
        if "total_chunks" in pipeline:
            RAG_DATA_CHUNKS_TOTAL.set(float(pipeline["total_chunks"]))

    chunking_data = _load_json(reports_dir / "chunking_report.json")
    if isinstance(chunking_data, dict):
        sources = chunking_data.get("sources", {})
        if isinstance(sources, dict):
            for src_name, cnt in sources.items():
                RAG_DATA_CHUNKS_BY_SOURCE.labels(source=str(src_name)).set(float(cnt))

    schema_data = _load_json(reports_dir / "schema_validation_report.json")
    if isinstance(schema_data, dict):
        total = float(schema_data.get("total_records_validated", 0))
        valid = float(schema_data.get("valid_records", 0))
        if total > 0:
            RAG_DATA_SCHEMA_VALIDATION_RATE.set(valid / total)

    cache_db = root / "data" / "embeddings" / "cache" / "embedding_cache.db"
    if cache_db.exists():
        try:
            conn = sqlite3.connect(f"file:{cache_db}?mode=ro", uri=True, timeout=2.0)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
            row = cur.fetchone()
            if row:
                table_name = row[0]
                cur.execute(f'SELECT COUNT(*) FROM "{table_name}"')
                count_val = cur.fetchone()[0]
                RAG_DATA_EMBEDDING_CACHE_VECTORS.set(float(count_val))
            conn.close()
        except Exception:
            idx_data = _load_json(reports_dir / "indexing_report.json")
            if isinstance(idx_data, dict):
                cached = idx_data.get("cache_statistics", {}).get("total_cached_vectors")
                if cached is not None:
                    RAG_DATA_EMBEDDING_CACHE_VECTORS.set(float(cached))

    model_file = root / "models" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    if model_file.exists():
        RAG_MODEL_ARTIFACT_SIZE_BYTES.labels(
            model="qwen2.5-1.5b-instruct-q4_k_m.gguf"
        ).set(float(model_file.stat().st_size))


def _collect_benchmark_and_drift_pipeline_metrics(root: Path) -> None:
    """Sections F & G: Unified 40-Question Benchmark & 3-Phase Drift Pipeline metrics (Zero PII)."""
    bench_dir = root / "results" / "benchmark"
    if bench_dir.exists():
        run_dirs = [p for p in bench_dir.glob("run_*") if p.is_dir()]
        BENCHMARK_HISTORICAL_RUNS_TOTAL.set(float(len(run_dirs)))
        summary = _load_json(bench_dir / "benchmark_summary.json")
        if isinstance(summary, dict):
            BENCHMARK_QUESTIONS_TOTAL.set(float(summary.get("total_questions", 0)))
            BENCHMARK_QUESTIONS_COMPLETED_TOTAL.set(float(summary.get("completed_questions", 0)))
            BENCHMARK_EVALUATION_FAILURES_TOTAL.set(float(summary.get("failed_questions", 0)))
            if summary.get("average_correctness") is not None:
                BENCHMARK_AVERAGE_CORRECTNESS.set(float(summary["average_correctness"]))
            if summary.get("average_faithfulness") is not None:
                BENCHMARK_AVERAGE_FAITHFULNESS.set(float(summary["average_faithfulness"]))
            if summary.get("average_retrieval_latency_seconds") is not None:
                BENCHMARK_AVERAGE_RETRIEVAL_LATENCY_SECONDS.set(
                    float(summary["average_retrieval_latency_seconds"])
                )
            if summary.get("average_generation_latency_seconds") is not None:
                BENCHMARK_AVERAGE_GENERATION_LATENCY_SECONDS.set(
                    float(summary["average_generation_latency_seconds"])
                )
            if summary.get("retrieval_hit_rate") is not None:
                BENCHMARK_RETRIEVAL_HIT_RATE.set(float(summary["retrieval_hit_rate"]))
            if summary.get("completed_timestamp_unix") is not None:
                BENCHMARK_LAST_RUN_TIMESTAMP_SECONDS.set(float(summary["completed_timestamp_unix"]))

    drift_dir = root / "results" / "drift"
    if drift_dir.exists():
        batch_dirs = [p for p in drift_dir.glob("batch_*") if p.is_dir()]
        summary = _load_json(drift_dir / "drift_summary.json")
        if isinstance(summary, dict):
            batches = max(len(batch_dirs), int(summary.get("total_batches_completed", 1)))
            DRIFT_SIMULATION_BATCHES_TOTAL.set(float(batches))

            phases = summary.get("phases", {})
            total_q = 0
            total_ev = 0
            for phase_name, pdata in phases.items():
                if not isinstance(pdata, dict):
                    continue
                q_cnt = int(pdata.get("queries_processed", 0))
                ev_cnt = int(pdata.get("drift_events_detected", 0))
                total_q += q_cnt
                total_ev += ev_cnt
                DRIFT_QUERIES_PROCESSED_TOTAL.labels(phase=phase_name).set(float(q_cnt))
                DRIFT_EVENTS_TOTAL.labels(phase=phase_name).set(float(ev_cnt))
                if pdata.get("mean_query_word_len") is not None:
                    DRIFT_PHASE_MEAN_QUERY_WORDS.labels(phase=phase_name).set(
                        float(pdata["mean_query_word_len"])
                    )
                if pdata.get("mean_retrieval_latency_seconds") is not None:
                    DRIFT_PHASE_MEAN_RETRIEVAL_LATENCY_SECONDS.labels(phase=phase_name).set(
                        float(pdata["mean_retrieval_latency_seconds"])
                    )
            DRIFT_QUERIES_PROCESSED_TOTAL.labels(phase="all").set(float(total_q))
            DRIFT_EVENTS_TOTAL.labels(phase="all").set(float(total_ev))

            det_obs = summary.get("detector_observations", {})
            if isinstance(det_obs, dict):
                adwin_obs = int(det_obs.get("ADWIN", 0))
                kswin_obs = int(det_obs.get("KSWIN", 0))
                DRIFT_DETECTOR_OBSERVATIONS_TOTAL.labels(detector="ADWIN").set(float(adwin_obs))
                DRIFT_DETECTOR_OBSERVATIONS_TOTAL.labels(detector="KSWIN").set(float(kswin_obs))
                DRIFT_DETECTOR_OBSERVATIONS_TOTAL.labels(detector="all").set(float(adwin_obs + kswin_obs))


def refresh_mlops_telemetry(force: bool = False, root_dir: Path | None = None) -> None:
    """Refreshes active MLOps pipeline gauges for Sections F, G, and H."""
    global _LAST_REFRESH_TS
    root = root_dir or Path(".")

    # Refresh lightweight DeepEval & benchmark/drift summaries live (<5ms)
    try:
        _collect_deepeval_metrics(root)
    except Exception as exc:
        logger.debug("DeepEval telemetry skipped: %s", exc)
    try:
        _collect_benchmark_and_drift_pipeline_metrics(root)
    except Exception as exc:
        logger.debug("Benchmark/drift telemetry skipped: %s", exc)

    now = time.time()
    if not force and (now - _LAST_REFRESH_TS) < _REFRESH_INTERVAL_SECONDS:
        return

    if not _LOCK.acquire(blocking=False):
        return
    try:
        if not force and (time.time() - _LAST_REFRESH_TS) < _REFRESH_INTERVAL_SECONDS:
            return
        try:
            _collect_data_and_model_metrics(root)
        except Exception as exc:
            logger.debug("Data/model telemetry skipped: %s", exc)
        _LAST_REFRESH_TS = time.time()
    finally:
        _LOCK.release()
