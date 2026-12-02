"""
Updates the RVCE Campus Assistant Grafana dashboard to organize all MLOps
pipeline sections A through K with the standardized heading convention:
  <Letter>. <MLOps Pipeline Heading> (<Existing Dashboard Heading>)

Preserves all existing panels (IDs 1-36) and row positions (A-F) untouched,
updates row titles A-F, and appends missing sections G-K backed by live
Prometheus MLOps telemetry metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

DASHBOARD_PATHS = [
    Path("monitoring/grafana/dashboards/rvce_mlops_monitoring.json"),
    Path("deployment_handoff/config/application_config/rvce_mlops_monitoring.json"),
]

SECTION_TITLE_RENAMES = {
    100: "A. Application Deployment & Serving (Application Overview)",
    200: "B. Data Retrieval & Processing Pipeline (RAG Performance & Retrieval Pipeline)",
    300: "C. Model Inference & Generation (Local LLM Generation Monitoring)",
    400: "D. Infrastructure & Runtime Management (Infrastructure & Docker Container Monitoring)",
    500: "E. Pipeline Reliability & Error Handling (Error Monitoring & Failure Diagnostic)",
    600: "F. Data & Model Drift Monitoring (Online Drift Detection \u2013 River)",
}

NEW_SECTION_IDS = {700, 800, 900, 1000, 1100, 1200} | set(range(37, 93))


def _stat_panel(
    panel_id: int,
    title: str,
    expr: str,
    x: int,
    y: int,
    w: int = 6,
    h: int = 4,
    unit: str = "short",
    graph_mode: str = "none",
    instant: bool = True,
    thresholds: list[dict] | None = None,
    mappings: list[dict] | None = None,
    color_mode: str = "value",
) -> dict:
    defaults: dict = {
        "color": {"mode": "thresholds" if thresholds else "palette-classic"},
        "unit": unit,
    }
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
    if mappings:
        defaults["mappings"] = mappings

    return {
        "datasource": {"type": "prometheus", "uid": "Prometheus"},
        "fieldConfig": {"defaults": defaults},
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": panel_id,
        "options": {
            "colorMode": color_mode,
            "graphMode": graph_mode,
            "justifyMode": "auto",
            "reduceOptions": {"calcs": ["lastNotNull"], "values": False},
        },
        "targets": [{"expr": expr, "instant": instant, "refId": "A"}],
        "title": title,
        "type": "stat",
    }


def _bargauge_panel(
    panel_id: int,
    title: str,
    expr: str,
    legend: str,
    x: int,
    y: int,
    w: int = 12,
    h: int = 7,
    unit: str = "short",
    min_val: float | None = 0,
    max_val: float | None = None,
    thresholds: list[dict] | None = None,
) -> dict:
    defaults: dict = {
        "color": {"mode": "thresholds" if thresholds else "palette-classic"},
        "unit": unit,
    }
    if min_val is not None:
        defaults["min"] = min_val
    if max_val is not None:
        defaults["max"] = max_val
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}

    return {
        "datasource": {"type": "prometheus", "uid": "Prometheus"},
        "fieldConfig": {"defaults": defaults},
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": panel_id,
        "options": {
            "displayMode": "gradient",
            "minVizHeight": 10,
            "minVizWidth": 0,
            "orientation": "horizontal",
            "reduceOptions": {"calcs": ["lastNotNull"], "values": False},
            "showUnfilled": True,
            "valueMode": "color",
        },
        "targets": [
            {
                "expr": expr,
                "instant": True,
                "legendFormat": legend,
                "refId": "A",
            }
        ],
        "title": title,
        "type": "bargauge",
    }


def _timeseries_panel(
    panel_id: int,
    title: str,
    targets: list[dict],
    x: int,
    y: int,
    w: int = 12,
    h: int = 7,
    unit: str = "short",
    fill_opacity: int = 15,
) -> dict:
    return {
        "datasource": {"type": "prometheus", "uid": "Prometheus"},
        "fieldConfig": {
            "defaults": {
                "color": {"mode": "palette-classic"},
                "custom": {"fillOpacity": fill_opacity},
                "unit": unit,
            }
        },
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": panel_id,
        "targets": targets,
        "title": title,
        "type": "timeseries",
    }


def _row_panel(row_id: int, title: str, y: int) -> dict:
    return {
        "collapsed": False,
        "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
        "id": row_id,
        "title": title,
        "type": "row",
    }


def build_sections_g_to_k(start_y: int) -> list[dict]:
    panels: list[dict] = []
    y = start_y

    # =========================================================================
    # SECTION F (Extension): Controlled 3-Phase Drift Pipeline Panels (IDs 79-84)
    # Placed directly inside Section F before Section G row (700)
    # =========================================================================
    panels.extend(
        [
            _stat_panel(
                79,
                "Controlled Drift Queries Processed (3 Phases)",
                "max(drift_queries_processed_total{phase=\"all\"}) or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                80,
                "Controlled Drift Events Detected (Total)",
                "max(drift_events_total{phase=\"all\"}) or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1},
                    {"color": "orange", "value": 3},
                ],
            ),
            _stat_panel(
                81,
                "Drift Detector Observations (ADWIN + KSWIN)",
                "max(drift_detector_observations_total{detector=\"all\"}) or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                82,
                "Completed Drift Evaluation Batches",
                "max(drift_simulation_batches_total) or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="short",
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                83,
                "Baseline vs Normal Replay vs Shifted Query Mean Word Length",
                "drift_phase_mean_query_words",
                "{{phase}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            _bargauge_panel(
                84,
                "Drift Events Flagged by Controlled Phase",
                "drift_events_total{phase!=\"all\"}",
                "{{phase}}",
                x=12,
                y=y,
                w=12,
                unit="short",
                min_val=0,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1},
                    {"color": "orange", "value": 3},
                ],
            ),
        ]
    )
    y += 7

    # =========================================================================
    # SECTION G: Model Evaluation & Validation (DeepEval Evaluation Monitoring)
    # =========================================================================
    panels.append(
        _row_panel(700, "G. Model Evaluation & Validation (DeepEval Evaluation Monitoring)", y)
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                37,
                "Overall DeepEval Score",
                "rag_deepeval_overall_score or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.7},
                    {"color": "green", "value": 0.85},
                ],
            ),
            _stat_panel(
                38,
                "Cases Evaluated (Latest Run)",
                "rag_deepeval_cases_evaluated or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                39,
                "Archived DeepEval Runs",
                "rag_deepeval_runs_total or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                40,
                "Latest Evaluation Duration",
                "rag_deepeval_last_duration_seconds or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="s",
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                41,
                "DeepEval RAG Metric Scores",
                "rag_deepeval_metric_score",
                "{{metric}}",
                x=0,
                y=y,
                w=12,
                unit="percentunit",
                min_val=0,
                max_val=1,
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.7},
                    {"color": "green", "value": 0.85},
                ],
            ),
            _bargauge_panel(
                42,
                "DeepEval Metric Pass Rates",
                "rag_deepeval_metric_pass_rate",
                "{{metric}}",
                x=12,
                y=y,
                w=12,
                unit="percentunit",
                min_val=0,
                max_val=1,
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.7},
                    {"color": "green", "value": 0.9},
                ],
            ),
        ]
    )
    y += 7
    panels.extend(
        [
            _stat_panel(
                85,
                "40Q Benchmark Completed Questions",
                "benchmark_questions_completed_total or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "yellow", "value": None},
                    {"color": "green", "value": 40},
                ],
            ),
            _stat_panel(
                86,
                "40Q Benchmark Average Correctness",
                "benchmark_average_correctness or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.65},
                    {"color": "green", "value": 0.8},
                ],
            ),
            _stat_panel(
                87,
                "40Q Benchmark Average Faithfulness",
                "benchmark_average_faithfulness or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.7},
                    {"color": "green", "value": 0.85},
                ],
            ),
            _stat_panel(
                88,
                "40Q Benchmark Retrieval Hit Rate",
                "benchmark_retrieval_hit_rate or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.75},
                    {"color": "green", "value": 0.9},
                ],
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _stat_panel(
                89,
                "40Q Avg Retrieval Latency",
                "benchmark_average_retrieval_latency_seconds or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="s",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 0.5},
                    {"color": "red", "value": 2.0},
                ],
            ),
            _stat_panel(
                90,
                "40Q Avg Generation Latency",
                "benchmark_average_generation_latency_seconds or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="s",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 20.0},
                    {"color": "red", "value": 45.0},
                ],
            ),
            _stat_panel(
                91,
                "40Q Benchmark Evaluation Failures",
                "benchmark_evaluation_failures_total or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1},
                    {"color": "red", "value": 5},
                ],
            ),
            _stat_panel(
                92,
                "Last Completed 40Q Benchmark Run",
                "(benchmark_last_run_timestamp_seconds * 1000) or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="dateTimeFromNow",
            ),
        ]
    )
    y += 4

    # =========================================================================
    # SECTION H: Data Ingestion, Processing & Versioning (Data Processing & Model Monitoring)
    # =========================================================================
    panels.append(
        _row_panel(800, "H. Data Ingestion, Processing & Versioning (Data Processing & Model Monitoring)", y)
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                43,
                "Qdrant Vector Points",
                "rag_data_qdrant_points or vector(0)",
                x=0,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                44,
                "Canonical Documents",
                "rag_data_canonical_documents or vector(0)",
                x=4,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                45,
                "Total Knowledge Chunks",
                "rag_data_chunks_total or vector(0)",
                x=8,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                46,
                "Cached Embedding Vectors",
                "rag_data_embedding_cache_vectors or vector(0)",
                x=12,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                47,
                "Schema Validation Pass Rate",
                "rag_data_schema_validation_rate or vector(0)",
                x=16,
                y=y,
                w=4,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.95},
                    {"color": "green", "value": 0.99},
                ],
            ),
            _stat_panel(
                48,
                "Local GGUF Model Size",
                "sum(rag_model_artifact_size_bytes) or vector(0)",
                x=20,
                y=y,
                w=4,
                unit="bytes",
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                49,
                "Knowledge Chunks by Ingestion Source",
                "rag_data_chunks_by_source",
                "{{source}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            _timeseries_panel(
                50,
                "Vector Index & Corpus Footprint Over Time",
                [
                    {
                        "expr": "rag_data_qdrant_points",
                        "legendFormat": "Qdrant Vector Points",
                        "refId": "A",
                    },
                    {
                        "expr": "rag_data_embedding_cache_vectors",
                        "legendFormat": "SQLite Cached Vectors",
                        "refId": "B",
                    },
                    {
                        "expr": "rag_data_canonical_documents",
                        "legendFormat": "Canonical Documents",
                        "refId": "C",
                    },
                ],
                x=12,
                y=y,
                w=12,
                unit="short",
            ),
        ]
    )
    y += 7

    # =========================================================================
    # SECTION I: Experiment Tracking & Model Versioning (MLflow Monitoring)
    # =========================================================================
    panels.append(
        _row_panel(900, "I. Experiment Tracking & Model Versioning (MLflow Monitoring)", y)
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                51,
                "Active MLflow Experiments",
                "max(rag_mlflow_experiments_total) or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                52,
                "Total Tracked MLflow Runs",
                "sum(rag_mlflow_runs_total) or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="short",
            ),
            _stat_panel(
                53,
                "Finished MLflow Runs",
                "sum(rag_mlflow_runs_total{status=\"FINISHED\"}) or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "yellow", "value": None},
                    {"color": "green", "value": 1},
                ],
            ),
            _stat_panel(
                54,
                "Best Grounded Claim Rate (MLflow)",
                "max(rag_mlflow_best_metric{metric=\"grounded_claim_rate\"}) or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.75},
                    {"color": "green", "value": 0.9},
                ],
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                55,
                "Tracked Runs per MLflow Experiment",
                "rag_mlflow_runs_by_experiment",
                "{{experiment}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            _bargauge_panel(
                56,
                "Best Recorded MLflow Generation Quality Metrics",
                "rag_mlflow_best_metric{metric=~\"grounded_claim_rate|citation_precision|answer_completeness|citation_coverage\"}",
                "{{metric}}",
                x=12,
                y=y,
                w=12,
                unit="percentunit",
                min_val=0,
                max_val=1,
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.5},
                    {"color": "green", "value": 0.85},
                ],
            ),
        ]
    )
    y += 7

    # =========================================================================
    # SECTION J: Model Governance & Pipeline Lineage (Governance & Reproducibility)
    # =========================================================================
    panels.append(
        _row_panel(1000, "J. Model Governance & Pipeline Lineage (Governance & Reproducibility)", y)
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                57,
                "Verified Run Provenance Ratio",
                "rag_governance_verified_provenance_ratio or vector(0)",
                x=0,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.8},
                    {"color": "green", "value": 0.99},
                ],
            ),
            _stat_panel(
                58,
                "PII Sanitization Guardrail",
                "rag_governance_privacy_sanitization or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="none",
                color_mode="background",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "green", "value": 1},
                ],
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"color": "red", "text": "DISABLED"},
                            "1": {"color": "green", "text": "ENFORCED"},
                        },
                    }
                ],
            ),
            _stat_panel(
                59,
                "DVC Reproducible Hit@K",
                "rag_governance_dvc_hit_rate or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="percentunit",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.8},
                    {"color": "green", "value": 0.95},
                ],
            ),
            _stat_panel(
                60,
                "Flagged Source Conflicts",
                "rag_governance_conflicts_flagged or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 10},
                    {"color": "orange", "value": 50},
                ],
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                61,
                "Data Lineage Hygiene & Deduplication",
                "rag_governance_duplicates_detected",
                "{{type}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            {
                "datasource": {"type": "prometheus", "uid": "Prometheus"},
                "fieldConfig": {"defaults": {"custom": {"align": "auto"}}},
                "gridPos": {"h": 7, "w": 12, "x": 12, "y": y},
                "id": 62,
                "options": {
                    "cellHeight": "sm",
                    "footer": {"show": False},
                    "showHeader": True,
                },
                "targets": [
                    {
                        "expr": "rag_governance_lineage_info",
                        "format": "table",
                        "instant": True,
                        "refId": "A",
                    }
                ],
                "transformations": [
                    {
                        "id": "organize",
                        "options": {
                            "excludeByName": {
                                "Time": True,
                                "Value": True,
                                "__name__": True,
                                "application": True,
                                "environment": True,
                                "instance": True,
                                "job": True,
                            },
                            "renameByName": {
                                "collection": "Qdrant Collection",
                                "embedding_model": "Embedding Model",
                                "model": "Production LLM",
                                "quantization": "Quantization",
                            },
                        },
                    }
                ],
                "title": "Active Production Model & Pipeline Lineage",
                "type": "table",
            },
        ]
    )
    y += 7

    # =========================================================================
    # SECTION K: Continuous Integration, Feedback & Improvement (Continuous Improvement Monitoring)
    # =========================================================================
    panels.append(
        _row_panel(
            1100,
            "K. Continuous Integration, Feedback & Improvement (Continuous Improvement Monitoring)",
            y,
        )
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                63,
                "Live Grounded Answer Rate",
                "(sum(rag_quality_grounded_responses_total{grounded=\"true\"}) / (sum(rag_quality_grounded_responses_total) > 0)) * 100 or vector(100)",
                x=0,
                y=y,
                w=6,
                unit="percent",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 80},
                    {"color": "green", "value": 95},
                ],
            ),
            _stat_panel(
                64,
                "Automated CI Test Suites",
                "rag_ci_test_suites_total or vector(0)",
                x=6,
                y=y,
                w=6,
                unit="short",
                thresholds=[
                    {"color": "yellow", "value": None},
                    {"color": "green", "value": 1},
                ],
            ),
            _stat_panel(
                65,
                "DVC Benchmark Retrieval Latency",
                "rag_ci_benchmark_latency_seconds or vector(0)",
                x=12,
                y=y,
                w=6,
                unit="s",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1.0},
                    {"color": "red", "value": 3.0},
                ],
            ),
            _stat_panel(
                66,
                "Retraining / Tuning Signal",
                "max(rag_improvement_retrain_signal) or vector(0)",
                x=18,
                y=y,
                w=6,
                unit="none",
                color_mode="background",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "orange", "value": 1},
                ],
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"color": "green", "text": "STABLE"},
                            "1": {"color": "orange", "text": "REVIEW RECOMMENDED"},
                        },
                    }
                ],
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _timeseries_panel(
                67,
                "Live Grounded vs Ungrounded Responses",
                [
                    {
                        "expr": "sum(rag_quality_grounded_responses_total) by (grounded)",
                        "legendFormat": "Grounded: {{grounded}}",
                        "refId": "A",
                    }
                ],
                x=0,
                y=y,
                w=12,
                unit="short",
                fill_opacity=20,
            ),
            _timeseries_panel(
                68,
                "Continuous Feedback: Live Citation Precision & Drift Signals",
                [
                    {
                        "expr": "rag_quality_citation_precision_last",
                        "legendFormat": "Live Citation Precision (0-1)",
                        "refId": "A",
                    },
                    {
                        "expr": "sum(rag_drift_detected_total) or vector(0)",
                        "legendFormat": "Cumulative Drift Signals",
                        "refId": "B",
                    },
                ],
                x=12,
                y=y,
                w=12,
                unit="short",
                fill_opacity=15,
            ),
        ]
    )
    y += 7

    # =========================================================================
    # SECTION L: DPDP Privacy & Governance Monitoring (DPDP Act, 2023)
    # =========================================================================
    panels.append(
        _row_panel(1200, "L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)", y)
    )
    y += 1
    panels.extend(
        [
            _stat_panel(
                69,
                "Total Data-Rights Requests",
                "sum(dpdp_rights_requests_total) or vector(0)",
                x=0,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                70,
                "Consent Records (Active)",
                "sum(dpdp_consent_records_total{status=\"granted\"}) or vector(0)",
                x=4,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                71,
                "Erasure Workflows Completed",
                "sum(dpdp_erasure_workflows_total{status=\"completed\"}) or vector(0)",
                x=8,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                72,
                "Grievances Logged",
                "sum(dpdp_grievances_total) or vector(0)",
                x=12,
                y=y,
                w=4,
                unit="short",
            ),
            _stat_panel(
                73,
                "Audit Chain Integrity",
                "max(dpdp_audit_chain_intact) or vector(0)",
                x=16,
                y=y,
                w=4,
                unit="none",
                color_mode="background",
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "green", "value": 1},
                ],
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"color": "red", "text": "CHECK FAILED"},
                            "1": {"color": "green", "text": "INTACT"},
                        },
                    }
                ],
            ),
            _stat_panel(
                74,
                "Governance API Failures (4xx/5xx)",
                "sum(dpdp_governance_api_failures_total) or vector(0)",
                x=20,
                y=y,
                w=4,
                unit="short",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1},
                    {"color": "red", "value": 10},
                ],
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            _bargauge_panel(
                75,
                "DPDP Rights Requests by Type & Status (Aggregate)",
                "dpdp_rights_requests_total",
                "{{request_type}} — {{status}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            {
                "datasource": {"type": "prometheus", "uid": "Prometheus"},
                "fieldConfig": {"defaults": {"color": {"mode": "palette-classic"}, "min": 0, "unit": "short"}},
                "gridPos": {"h": 7, "w": 12, "x": 12, "y": y},
                "id": 76,
                "options": {
                    "displayMode": "gradient",
                    "minVizHeight": 10,
                    "minVizWidth": 0,
                    "orientation": "horizontal",
                    "reduceOptions": {"calcs": ["lastNotNull"], "values": False},
                    "showUnfilled": True,
                    "valueMode": "color",
                },
                "targets": [
                    {
                        "expr": "dpdp_consent_records_total",
                        "instant": True,
                        "legendFormat": "Consent: {{status}}",
                        "refId": "A",
                    },
                    {
                        "expr": "dpdp_grievances_total",
                        "instant": True,
                        "legendFormat": "Grievance: {{status}}",
                        "refId": "B",
                    },
                ],
                "title": "Consent Records & Grievances by Status (Aggregate)",
                "type": "bargauge",
            },
        ]
    )
    y += 7
    panels.extend(
        [
            _bargauge_panel(
                77,
                "Security Incidents (Simulated Drills) by Severity",
                "dpdp_security_incidents_total",
                "Severity: {{severity}}",
                x=0,
                y=y,
                w=12,
                unit="short",
                min_val=0,
            ),
            _timeseries_panel(
                78,
                "Immutable Audit Events & Governance API Failures Over Time",
                [
                    {
                        "expr": "sum(dpdp_audit_events_total) by (result)",
                        "legendFormat": "Audit Result: {{result}}",
                        "refId": "A",
                    },
                    {
                        "expr": "sum(dpdp_governance_api_failures_total) by (status_code)",
                        "legendFormat": "Gov API HTTP {{status_code}}",
                        "refId": "B",
                    },
                ],
                x=12,
                y=y,
                w=12,
                unit="short",
                fill_opacity=15,
            ),
        ]
    )

    return panels


def update_dashboard() -> None:
    primary = DASHBOARD_PATHS[0]
    with open(primary, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Preserve all existing panels A-F untouched except row titles 100-600 and Section D & F PromQL fixes
    section_d_panel_updates = {
        21: [
            {
                "expr": 'sum by (name) (rate(container_cpu_usage_seconds_total{name=~"rvce.*"}[2m])) * 100',
                "legendFormat": "{{name}} (% of 1 CPU core)",
                "refId": "A",
            },
            {
                "expr": '(sum by (name) (rate(container_cpu_usage_seconds_total{name=~"rvce.*"}[2m])) / scalar(machine_cpu_cores)) * 100',
                "legendFormat": "{{name}} (% of total host cores)",
                "refId": "B",
            },
        ],
        22: [
            {
                "expr": 'container_memory_working_set_bytes{name=~"rvce.*"}',
                "legendFormat": "{{name}} Working Set",
                "refId": "A",
            },
            {
                "expr": 'container_memory_rss{name=~"rvce.*"}',
                "legendFormat": "{{name}} RSS",
                "refId": "B",
            },
            {
                "expr": 'container_spec_memory_limit_bytes{name=~"rvce.*"} > 0',
                "legendFormat": "{{name}} Memory Limit",
                "refId": "C",
            },
        ],
        23: [
            {
                "expr": 'sum by (name, interface) (rate(container_network_receive_bytes_total{name=~"rvce.*",interface!="lo",interface!=""}[2m]))',
                "legendFormat": "Rx: {{name}} ({{interface}})",
                "refId": "A",
            },
            {
                "expr": 'sum by (name, interface) (rate(container_network_transmit_bytes_total{name=~"rvce.*",interface!="lo",interface!=""}[2m]))',
                "legendFormat": "Tx: {{name}} ({{interface}})",
                "refId": "B",
            },
        ],
    }
    section_e_panel_updates = {
        24: [
            {
                "expr": "sum by (status) (http_client_errors_total)",
                "legendFormat": "4xx Total: HTTP {{status}}",
                "refId": "A",
            },
            {
                "expr": "sum by (endpoint, status) (rate(http_client_errors_total[5m]))",
                "legendFormat": "4xx Rate/s: {{endpoint}} ({{status}})",
                "refId": "B",
            },
        ],
        25: [
            {
                "expr": "sum by (status) (http_server_errors_total)",
                "legendFormat": "5xx Total: HTTP {{status}}",
                "refId": "A",
            },
            {
                "expr": "sum by (endpoint, status) (rate(http_server_errors_total[5m]))",
                "legendFormat": "5xx Rate/s: {{endpoint}} ({{status}})",
                "refId": "B",
            },
            {
                "expr": "sum by (exception_type) (backend_exceptions_total)",
                "legendFormat": "Exception: {{exception_type}}",
                "refId": "C",
            },
        ],
        26: [
            {
                "expr": "sum by (stage, error_type) (rag_pipeline_errors_total)",
                "legendFormat": "Pipeline: {{stage}} / {{error_type}}",
                "refId": "A",
            },
            {
                "expr": "sum by (error_type) (rag_generation_errors_total)",
                "legendFormat": "Error Total: {{error_type}}",
                "refId": "B",
            },
            {
                "expr": "sum by (stage) (rag_retrieval_errors_total)",
                "legendFormat": "Retrieval Stage: {{stage}}",
                "refId": "C",
            },
            {
                "expr": "sum by (provider) (llm_timeout_errors_total)",
                "legendFormat": "LLM Timeout: {{provider}}",
                "refId": "D",
            },
        ],
    }
    section_f_expr_updates = {
        27: ("sum(rag_drift_queries_observed_total) or vector(0)", False),
        28: ("sum(rag_drift_detected_total) or vector(0)", False),
        29: ("count(rag_drift_detector_status == 1) or vector(0)", True),
        30: ("count(rag_drift_detector_status == 0) or vector(0)", True),
        31: ("(time() - max(rag_drift_last_detection_timestamp > 0)) or vector(0)", True),
        32: ("sum(rag_drift_detector_errors_total) or vector(0)", True),
        33: ("sum(rag_drift_detected_total) by (detector)", False),
        34: ("sum(rag_drift_detected_total) by (feature)", False),
        35: (
            'rag_drift_feature_value{feature=~"query_char_len|query_word_len|total_query_latency_seconds|retrieval_latency_seconds|llm_generation_latency_seconds"}',
            False,
        ),
    }
    preserved_panels = []
    for p in data.get("panels", []):
        pid = p.get("id")
        if pid in NEW_SECTION_IDS:
            continue
        if pid in SECTION_TITLE_RENAMES:
            p["title"] = SECTION_TITLE_RENAMES[pid]
        if pid in section_d_panel_updates:
            p["targets"] = section_d_panel_updates[pid]
            if pid == 22:
                p.setdefault("fieldConfig", {}).setdefault("defaults", {})["unit"] = "bytes"
        if pid in section_e_panel_updates:
            p["targets"] = section_e_panel_updates[pid]
            p.setdefault("fieldConfig", {}).setdefault("defaults", {})["unit"] = "short"
        if pid in section_f_expr_updates and p.get("targets"):
            expr_val, instant_val = section_f_expr_updates[pid]
            p["targets"][0]["expr"] = expr_val
            p["targets"][0]["instant"] = instant_val
        preserved_panels.append(p)

    # Compute exact start_y right after Section F
    max_y = max(
        p.get("gridPos", {}).get("y", 0) + p.get("gridPos", {}).get("h", 0)
        for p in preserved_panels
    )
    new_panels = build_sections_g_to_k(start_y=max_y + 1)

    data["panels"] = preserved_panels + new_panels
    data["version"] = int(data.get("version", 1)) + 1

    for target in DASHBOARD_PATHS:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")

    rows = [p for p in data["panels"] if p.get("type") == "row"]
    print(f"Updated {len(DASHBOARD_PATHS)} dashboard files successfully.")
    print(f"Total sections: {len(rows)} | Total panels: {len(data['panels'])} | Version: {data['version']}")
    for r in rows:
        print(f"  Row {r['id']:4d} (y={r['gridPos']['y']:3d}): {r['title']}")


if __name__ == "__main__":
    update_dashboard()
