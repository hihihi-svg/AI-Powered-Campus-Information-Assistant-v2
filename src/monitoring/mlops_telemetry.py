"""
Lightweight, Failure-Isolated MLOps Pipeline Telemetry Collector.

Reads local persisted evaluation, DVC, MLflow, governance, and CI artifacts
already mounted inside the backend container to populate Prometheus gauges
for Grafana Sections G, H, I, J, and K.

Design guarantees:
  - Throttled refresh (default every 60 seconds) to keep /metrics scrapes < 10ms.
  - Thread-safe with non-blocking failure isolation (never breaks /metrics or /query).
  - Zero external API calls; purely local file reads from bind-mounted directories.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import yaml

from src.monitoring.metrics import (
    RAG_DEEPEVAL_OVERALL_SCORE,
    RAG_DEEPEVAL_METRIC_SCORE,
    RAG_DEEPEVAL_METRIC_PASS_RATE,
    RAG_DEEPEVAL_CASES_EVALUATED,
    RAG_DEEPEVAL_RUNS_TOTAL,
    RAG_DEEPEVAL_LAST_DURATION_SECONDS,
    RAG_DATA_QDRANT_POINTS,
    RAG_DATA_CANONICAL_DOCUMENTS,
    RAG_DATA_CHUNKS_TOTAL,
    RAG_DATA_EMBEDDING_CACHE_VECTORS,
    RAG_DATA_SCHEMA_VALIDATION_RATE,
    RAG_DATA_CHUNKS_BY_SOURCE,
    RAG_MODEL_ARTIFACT_SIZE_BYTES,
    RAG_MLFLOW_EXPERIMENTS_TOTAL,
    RAG_MLFLOW_RUNS_TOTAL,
    RAG_MLFLOW_RUNS_BY_EXPERIMENT,
    RAG_MLFLOW_BEST_METRIC,
    RAG_GOVERNANCE_VERIFIED_PROVENANCE_RATIO,
    RAG_GOVERNANCE_PRIVACY_SANITIZATION,
    RAG_GOVERNANCE_DVC_HIT_RATE,
    RAG_GOVERNANCE_CONFLICTS_FLAGGED,
    RAG_GOVERNANCE_DUPLICATES_DETECTED,
    RAG_GOVERNANCE_LINEAGE_INFO,
    RAG_CI_TEST_SUITES_TOTAL,
    RAG_CI_BENCHMARK_LATENCY_SECONDS,
    RAG_IMPROVEMENT_RETRAIN_SIGNAL,
    DPDP_RIGHTS_REQUESTS_TOTAL,
    DPDP_CONSENT_RECORDS_TOTAL,
    DPDP_ERASURE_WORKFLOWS_TOTAL,
    DPDP_GRIEVANCES_TOTAL,
    DPDP_SECURITY_INCIDENTS_TOTAL,
    DPDP_AUDIT_EVENTS_TOTAL,
    DPDP_AUDIT_CHAIN_INTACT,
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

_MLFLOW_STATUS_MAP = {
    1: "RUNNING",
    2: "SCHEDULED",
    3: "FINISHED",
    4: "FAILED",
    5: "KILLED",
}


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
    if cases is not None:
        RAG_DEEPEVAL_CASES_EVALUATED.set(float(cases))

    duration = data.get("total_duration_seconds")
    if duration is not None:
        RAG_DEEPEVAL_LAST_DURATION_SECONDS.set(float(duration))

    aggregates = data.get("aggregates", {})
    if isinstance(aggregates, dict):
        for metric_name, stats in aggregates.items():
            if not isinstance(stats, dict):
                continue
            mean_score = stats.get("mean_score")
            pass_rate = stats.get("pass_rate")
            if mean_score is not None:
                RAG_DEEPEVAL_METRIC_SCORE.labels(metric=metric_name).set(float(mean_score))
            if pass_rate is not None:
                RAG_DEEPEVAL_METRIC_PASS_RATE.labels(metric=metric_name).set(float(pass_rate))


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

        retrieval = dvc_data.get("retrieval", {})
        if "hit_rate_at_k" in retrieval:
            RAG_GOVERNANCE_DVC_HIT_RATE.set(float(retrieval["hit_rate_at_k"]))
        if "average_latency_seconds" in retrieval:
            RAG_CI_BENCHMARK_LATENCY_SECONDS.set(float(retrieval["average_latency_seconds"]))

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

    # SQLite embedding cache count
    cache_db = root / "data" / "embeddings" / "cache" / "embedding_cache.db"
    if cache_db.exists():
        try:
            conn = sqlite3.connect(f"file:{cache_db}?mode=ro", uri=True, timeout=2.0)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
            row = cur.fetchone()
            if row:
                table_name = row[0]
                cur.execute(f"SELECT COUNT(*) FROM \"{table_name}\"")
                count_val = cur.fetchone()[0]
                RAG_DATA_EMBEDDING_CACHE_VECTORS.set(float(count_val))
            conn.close()
        except Exception:
            idx_data = _load_json(reports_dir / "indexing_report.json")
            if isinstance(idx_data, dict):
                cached = idx_data.get("cache_statistics", {}).get("total_cached_vectors")
                if cached is not None:
                    RAG_DATA_EMBEDDING_CACHE_VECTORS.set(float(cached))

    # Local GGUF model size
    model_file = root / "models" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    if model_file.exists():
        RAG_MODEL_ARTIFACT_SIZE_BYTES.labels(
            model="qwen2.5-1.5b-instruct-q4_k_m.gguf"
        ).set(float(model_file.stat().st_size))


def _collect_mlflow_metrics(root: Path) -> None:
    """Section I: Experiment Tracking & Model Versioning (MLflow)."""
    mlruns_dir = root / "mlruns"
    active_experiments = 0
    status_counts: dict[str, int] = {"FINISHED": 0, "RUNNING": 0, "FAILED": 0}
    best_metrics: dict[str, float] = {}

    if mlruns_dir.exists():
        for exp_dir in mlruns_dir.iterdir():
            if not exp_dir.is_dir() or exp_dir.name.startswith(".") or exp_dir.name == "models":
                continue
            meta_file = exp_dir / "meta.yaml"
            if not meta_file.exists():
                continue
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    exp_meta = yaml.safe_load(f) or {}
            except Exception:
                continue

            if exp_meta.get("lifecycle_stage") != "active":
                continue

            exp_name = str(exp_meta.get("name") or exp_dir.name)
            active_experiments += 1
            run_count = 0

            for run_dir in exp_dir.iterdir():
                if not run_dir.is_dir() or run_dir.name == "tags":
                    continue
                run_meta_file = run_dir / "meta.yaml"
                if not run_meta_file.exists():
                    continue
                try:
                    with open(run_meta_file, "r", encoding="utf-8") as f:
                        run_meta = yaml.safe_load(f) or {}
                except Exception:
                    continue

                if run_meta.get("lifecycle_stage") != "active":
                    continue

                run_count += 1
                raw_status = run_meta.get("status", 3)
                status_str = (
                    _MLFLOW_STATUS_MAP.get(int(raw_status), str(raw_status))
                    if isinstance(raw_status, int) or str(raw_status).isdigit()
                    else str(raw_status).upper()
                )
                status_counts[status_str] = status_counts.get(status_str, 0) + 1

                # Inspect key tracked quality metrics
                metrics_dir = run_dir / "metrics"
                if metrics_dir.exists():
                    for key_metric in (
                        "grounded_claim_rate",
                        "citation_precision",
                        "answer_completeness",
                        "citation_coverage",
                        "tokens_per_second",
                        "retrieval_hit_rate",
                        "average_correctness",
                        "average_faithfulness",
                        "average_keyword_recall",
                    ):
                        mfile = metrics_dir / key_metric
                        if mfile.exists():
                            try:
                                lines = mfile.read_text(encoding="utf-8").strip().splitlines()
                                if lines:
                                    parts = lines[-1].split()
                                    if len(parts) >= 2:
                                        val = float(parts[1])
                                        if key_metric not in best_metrics or val > best_metrics[key_metric]:
                                            best_metrics[key_metric] = val
                            except Exception:
                                pass

            RAG_MLFLOW_RUNS_BY_EXPERIMENT.labels(experiment=exp_name).set(float(run_count))

    RAG_MLFLOW_EXPERIMENTS_TOTAL.set(float(active_experiments))
    for st, cnt in status_counts.items():
        RAG_MLFLOW_RUNS_TOTAL.labels(status=st).set(float(cnt))
    for m_name, m_val in best_metrics.items():
        RAG_MLFLOW_BEST_METRIC.labels(metric=m_name).set(float(m_val))


def _collect_governance_and_ci_metrics(root: Path) -> None:
    """Section J (Governance & Lineage) and Section K (CI & Continuous Improvement)."""
    reports_dir = root / "data" / "reports"

    # Provenance audit ratio
    prov_data = _load_json(reports_dir / "mlflow_provenance_audit.json")
    if isinstance(prov_data, list) and len(prov_data) > 0:
        genuine = sum(1 for r in prov_data if isinstance(r, dict) and r.get("provenance") == "genuine")
        RAG_GOVERNANCE_VERIFIED_PROVENANCE_RATIO.set(genuine / len(prov_data))
    else:
        RAG_GOVERNANCE_VERIFIED_PROVENANCE_RATIO.set(1.0)

    # Privacy sanitization guardrail
    sanitize = os.getenv("LANGSMITH_SANITIZE_TRACES", "true").strip().lower() in ("1", "true", "yes")
    RAG_GOVERNANCE_PRIVACY_SANITIZATION.set(1.0 if sanitize else 0.0)

    # Data hygiene conflicts & duplicates
    cleaning_data = _load_json(reports_dir / "cleaning_report.json")
    if isinstance(cleaning_data, dict):
        if "conflicts_flagged" in cleaning_data:
            RAG_GOVERNANCE_CONFLICTS_FLAGGED.set(float(cleaning_data["conflicts_flagged"]))
        if "exact_duplicates" in cleaning_data:
            RAG_GOVERNANCE_DUPLICATES_DETECTED.labels(type="exact_duplicates").set(
                float(cleaning_data["exact_duplicates"])
            )
        if "near_duplicate_pairs" in cleaning_data:
            RAG_GOVERNANCE_DUPLICATES_DETECTED.labels(type="near_duplicate_pairs").set(
                float(cleaning_data["near_duplicate_pairs"])
            )

    # Active lineage info
    RAG_GOVERNANCE_LINEAGE_INFO.labels(
        model="Qwen2.5-1.5B-Instruct",
        quantization="Q4_K_M",
        embedding_model="BAAI/bge-small-en-v1.5",
        collection="rvce_campus_knowledge",
    ).set(1.0)

    # Automated CI test suites count
    tests_dir = root / "tests"
    if tests_dir.exists():
        test_files = list(tests_dir.glob("test_*.py"))
        RAG_CI_TEST_SUITES_TOTAL.set(float(len(test_files)))

    # Retraining / tuning signal derived from River drift state (active drift or recent drift within 1h)
    retrain_needed = 0.0
    try:
        from src.monitoring.drift import get_drift_monitor

        drift_status = get_drift_monitor().get_status()
        if drift_status.get("total_drift_events", 0) > 0:
            now_ts = time.time()
            features = drift_status.get("features", {})
            if any(
                f.get("status") != "nominal"
                or (
                    f.get("last_drift_timestamp") is not None
                    and (now_ts - float(f["last_drift_timestamp"])) < 3600.0
                )
                for f in features.values()
            ):
                retrain_needed = 1.0
    except Exception:
        pass
    RAG_IMPROVEMENT_RETRAIN_SIGNAL.set(retrain_needed)


def _collect_dpdp_governance_metrics(root: Path) -> None:
    """Section L: DPDP Privacy & Governance aggregate metrics (strictly zero PII labels)."""
    from src.governance.database import get_connection, init_governance_db, verify_audit_chain

    init_governance_db()
    conn = get_connection()
    try:
        # Rights requests by type and status
        rights_matrix = {
            (rt, st): 0
            for rt in ("access", "correction", "erasure")
            for st in ("submitted", "in_review", "completed", "rejected")
        }
        for row in conn.execute(
            "SELECT request_type, status, COUNT(*) AS cnt FROM rights_requests GROUP BY request_type, status"
        ).fetchall():
            rights_matrix[(row["request_type"], row["status"])] = int(row["cnt"])
        for (rt, st), cnt in rights_matrix.items():
            DPDP_RIGHTS_REQUESTS_TOTAL.labels(request_type=rt, status=st).set(float(cnt))

        # Erasure workflows by status
        erasure_counts = {"submitted": 0, "in_review": 0, "completed": 0, "rejected": 0}
        for row in conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM rights_requests WHERE request_type = 'erasure' GROUP BY status"
        ).fetchall():
            erasure_counts[row["status"]] = int(row["cnt"])
        for st, cnt in erasure_counts.items():
            DPDP_ERASURE_WORKFLOWS_TOTAL.labels(status=st).set(float(cnt))

        # Consent records by status
        consent_counts = {"granted": 0, "withdrawn": 0}
        for row in conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM consent_records GROUP BY status"
        ).fetchall():
            consent_counts[row["status"]] = int(row["cnt"])
        for st, cnt in consent_counts.items():
            DPDP_CONSENT_RECORDS_TOTAL.labels(status=st).set(float(cnt))

        # Grievances by status
        grievance_counts = {"open": 0, "under_review": 0, "resolved": 0}
        for row in conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM grievances GROUP BY status"
        ).fetchall():
            grievance_counts[row["status"]] = int(row["cnt"])
        for st, cnt in grievance_counts.items():
            DPDP_GRIEVANCES_TOTAL.labels(status=st).set(float(cnt))

        # Security incidents (simulated) by severity
        inc_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for row in conn.execute(
            "SELECT severity, COUNT(*) AS cnt FROM security_incidents GROUP BY severity"
        ).fetchall():
            inc_counts[row["severity"]] = int(row["cnt"])
        for sev, cnt in inc_counts.items():
            DPDP_SECURITY_INCIDENTS_TOTAL.labels(severity=sev).set(float(cnt))

        # Audit events by result
        audit_counts = {"success": 0, "denied": 0, "error": 0}
        for row in conn.execute(
            "SELECT result, COUNT(*) AS cnt FROM audit_logs GROUP BY result"
        ).fetchall():
            audit_counts[row["result"]] = int(row["cnt"])
        for res_key, cnt in audit_counts.items():
            DPDP_AUDIT_EVENTS_TOTAL.labels(result=res_key).set(float(cnt))

        chain = verify_audit_chain(conn)
        DPDP_AUDIT_CHAIN_INTACT.set(1.0 if chain.get("intact") else 0.0)
    finally:
        conn.close()


def _collect_benchmark_and_drift_pipeline_metrics(root: Path) -> None:
    """Sections F & G: Unified 40-Question Benchmark & 3-Phase Drift Pipeline metrics (Zero PII)."""
    # 1. Benchmark summary metrics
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

    # 2. Controlled 3-phase River drift pipeline metrics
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
            for phase_name in ("baseline", "normal_replay", "drift_simulation"):
                pdata = phases.get(phase_name, {})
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
    """Refreshes all MLOps pipeline gauges (throttled to 60s; DPDP & benchmark/drift summaries live)."""
    global _LAST_REFRESH_TS
    root = root_dir or Path(".")

    # Always refresh lightweight SQLite DPDP, MLflow file store & benchmark/drift summaries (<5ms) for live Grafana updates
    try:
        _collect_dpdp_governance_metrics(root)
    except Exception as exc:
        logger.debug("DPDP governance telemetry skipped: %s", exc)
    try:
        _collect_mlflow_metrics(root)
    except Exception as exc:
        logger.debug("MLflow telemetry skipped: %s", exc)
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
        for collector in (
            _collect_deepeval_metrics,
            _collect_data_and_model_metrics,
            _collect_mlflow_metrics,
            _collect_governance_and_ci_metrics,
        ):
            try:
                collector(root)
            except Exception as exc:
                logger.debug("MLOps telemetry collector %s skipped: %s", collector.__name__, exc)
        _LAST_REFRESH_TS = time.time()
    finally:
        _LOCK.release()
