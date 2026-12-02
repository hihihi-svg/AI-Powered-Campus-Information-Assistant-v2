"""
Generates the dedicated Phase 3 Azure Grafana dashboard:
  Title : RAG Drift Monitoring — Azure
  UID   : rag-drift-monitoring-azure
  Output: monitoring/grafana/dashboards/rag_drift_monitoring.json

Includes all 18 required panels with Azure Prometheus datasource (PBFA97CFB590B2093),
mild/moderate/severe severity thresholds, and strict separation from real production traffic.
Never overwrites the existing 104-panel dashboard (rvce_mlops_monitoring.json).
"""

from __future__ import annotations

import json
from pathlib import Path

OUT_PATH = Path("monitoring/grafana/dashboards/rag_drift_monitoring.json")
DS_UID = "PBFA97CFB590B2093"


def _ds() -> dict:
    return {"type": "prometheus", "uid": DS_UID}


def _row(pid: int, title: str, y: int) -> dict:
    return {"collapsed": False, "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "id": pid, "title": title, "type": "row"}


def _stat(
    pid: int,
    title: str,
    expr: str,
    x: int,
    y: int,
    w: int = 4,
    h: int = 4,
    unit: str = "short",
    color_mode: str = "value",
    thresholds: list | None = None,
    mappings: list | None = None,
) -> dict:
    defaults: dict = {"color": {"mode": "thresholds" if thresholds else "palette-classic"}, "unit": unit}
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
    if mappings:
        defaults["mappings"] = mappings
    return {
        "datasource": _ds(),
        "fieldConfig": {"defaults": defaults},
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": pid,
        "options": {
            "colorMode": color_mode,
            "graphMode": "none",
            "justifyMode": "auto",
            "reduceOptions": {"calcs": ["lastNotNull"], "values": False},
        },
        "targets": [{"datasource": _ds(), "expr": expr, "instant": True, "refId": "A"}],
        "title": title,
        "type": "stat",
    }


def _ts(pid: int, title: str, targets: list[dict], x: int, y: int, w: int = 12, h: int = 7, unit: str = "short", thresholds: list | None = None) -> dict:
    defaults: dict = {"color": {"mode": "palette-classic"}, "custom": {"fillOpacity": 15}, "unit": unit}
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
        defaults["custom"]["thresholdsStyle"] = {"mode": "line"}
    return {
        "datasource": _ds(),
        "fieldConfig": {"defaults": defaults},
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": pid,
        "targets": [{"datasource": _ds(), **t} for t in targets],
        "title": title,
        "type": "timeseries",
    }


def _bargauge(pid: int, title: str, targets: list[dict], x: int, y: int, w: int = 12, h: int = 7, unit: str = "short", min_v: float = 0.0, max_v: float | None = None, thresholds: list | None = None) -> dict:
    defaults: dict = {"color": {"mode": "thresholds" if thresholds else "palette-classic"}, "min": min_v, "unit": unit}
    if max_v is not None:
        defaults["max"] = max_v
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
    return {
        "datasource": _ds(),
        "fieldConfig": {"defaults": defaults},
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "id": pid,
        "options": {
            "displayMode": "gradient",
            "minVizHeight": 10,
            "minVizWidth": 0,
            "orientation": "horizontal",
            "reduceOptions": {"calcs": ["lastNotNull"], "values": False},
            "showUnfilled": True,
            "valueMode": "color",
        },
        "targets": [{"datasource": _ds(), "instant": True, **t} for t in targets],
        "title": title,
        "type": "bargauge",
    }


def build_dashboard() -> dict:
    panels = []
    y = 0

    # Row 1: Worker Lifecycle & Executive Overview
    panels.append(_row(100, "1. Synthetic Drift Simulation Worker & Stage Overview", y))
    y += 1
    panels.extend([
        # Panel 1: Drift simulation worker status
        _stat(
            1,
            "Drift Simulation Worker Status",
            "max(rag_drift_simulation_worker_status) or vector(0)",
            x=0, y=y, w=4, unit="none", color_mode="background",
            thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}, {"color": "yellow", "value": 2}, {"color": "orange", "value": 3}],
            mappings=[{"type": "value", "options": {
                "0": {"color": "red", "text": "STOPPED"},
                "1": {"color": "green", "text": "RUNNING"},
                "2": {"color": "yellow", "text": "PAUSED"},
                "3": {"color": "orange", "text": "BACKOFF / UNHEALTHY"},
            }}],
        ),
        # Panel 2: Current simulation stage
        _stat(
            2,
            "Current Simulation Stage (Active=1)",
            'sum by (stage) (rag_drift_simulation_stage_info == 1) or vector(0)',
            x=4, y=y, w=4, unit="short",
            thresholds=[{"color": "blue", "value": None}, {"color": "green", "value": 1}],
        ),
        # Panel 3: Total synthetic queries
        _stat(
            3,
            "Total Synthetic Queries Executed",
            "sum(rag_drift_simulation_queries_total) or vector(0)",
            x=8, y=y, w=4, unit="short",
            thresholds=[{"color": "blue", "value": None}, {"color": "green", "value": 1}],
        ),
        # Panel 12: Out-of-domain detection rate
        _stat(
            12,
            "Out-of-Domain Detection Rate",
            "max(rag_drift_simulation_out_of_domain_rate) or vector(0)",
            x=12, y=y, w=4, unit="percentunit",
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.10}, {"color": "orange", "value": 0.25}, {"color": "red", "value": 0.45}],
        ),
        # Panel 13: Empty retrieval rate
        _stat(
            13,
            "Empty Retrieval Rate",
            "max(rag_drift_simulation_empty_retrieval_rate) or vector(0)",
            x=16, y=y, w=4, unit="percentunit",
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.05}, {"color": "orange", "value": 0.15}, {"color": "red", "value": 0.30}],
        ),
        # Panel 18: Overall system degradation indicator
        _stat(
            18,
            "Overall System Degradation Index",
            'max(rag_drift_simulation_drift_score_current{detector="overall_degradation_index"}) or vector(0)',
            x=20, y=y, w=4, unit="percentunit", color_mode="background",
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.20}, {"color": "orange", "value": 0.40}, {"color": "red", "value": 0.60}],
        ),
    ])
    y += 4

    # Row 2: Drift Trajectory & Query Volume
    panels.append(_row(200, "2. Query Distribution & Drift Score Trajectories Over Time", y))
    y += 1
    panels.extend([
        # Panel 4: Query distribution over time (synthetic vs real production separation)
        _ts(
            4,
            "Query Distribution Over Time (Synthetic by Stage vs Production)",
            [
                {"expr": "sum by (stage) (rag_drift_simulation_queries_total)", "legendFormat": "Synthetic: {{stage}}", "refId": "A"},
                {"expr": 'sum(rag_queries_total{status="success"}) or vector(0)', "legendFormat": "Real Production Queries", "refId": "B"},
            ],
            x=0, y=y, w=12, h=8, unit="short",
        ),
        # Panel 5: Drift score over time (with mild/moderate/severe lines)
        _ts(
            5,
            "Drift Scores Over Time (All Statistical, Embedding & Quality Detectors)",
            [
                {"expr": "rag_drift_simulation_drift_score_current", "legendFormat": "{{detector}}", "refId": "A"},
            ],
            x=12, y=y, w=12, h=8, unit="short",
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.20}, {"color": "orange", "value": 0.40}, {"color": "red", "value": 0.60}],
        ),
    ])
    y += 8

    # Row 3: Embedding, Language & Topic Distributions
    panels.append(_row(300, "3. Embedding, Language & Topic Distribution Drift", y))
    y += 1
    panels.extend([
        # Panel 6: Query embedding distance
        _bargauge(
            6,
            "Query Embedding Cosine Distance from Stage-1 Baseline (by Category)",
            [{"expr": "rag_drift_simulation_embedding_distance_avg", "legendFormat": "{{drift_type}}", "refId": "A"}],
            x=0, y=y, w=8, h=8, unit="short", min_v=0.0, max_v=1.0,
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.25}, {"color": "orange", "value": 0.40}, {"color": "red", "value": 0.55}],
        ),
        # Panel 7: Language distribution
        _bargauge(
            7,
            "Detected Language Group Distribution",
            [{"expr": "rag_drift_simulation_language_distribution", "legendFormat": "{{language_group}}", "refId": "A"}],
            x=8, y=y, w=8, h=8, unit="short", min_v=0.0,
        ),
        # Panel 8: Topic distribution
        _bargauge(
            8,
            "Topic / Drift Category Query Distribution",
            [{"expr": "rag_drift_simulation_topic_distribution", "legendFormat": "{{drift_type}}", "refId": "A"}],
            x=16, y=y, w=8, h=8, unit="short", min_v=0.0,
        ),
    ])
    y += 8

    # Row 4: Retrieval Quality, Latency & Groundedness
    panels.append(_row(400, "4. Retrieval Similarity, Latency & Groundedness by Drift Category", y))
    y += 1
    panels.extend([
        # Panel 9: Retrieval similarity distribution
        _bargauge(
            9,
            "Mean Top-1 Retrieval Similarity Score by Drift Category",
            [{"expr": "rag_drift_simulation_retrieval_similarity_avg", "legendFormat": "{{drift_type}}", "refId": "A"}],
            x=0, y=y, w=8, h=8, unit="short", min_v=0.0,
            thresholds=[{"color": "red", "value": None}, {"color": "yellow", "value": 0.015}, {"color": "green", "value": 0.025}],
        ),
        # Panel 10: Retrieval latency
        _ts(
            10,
            "Synthetic Drift Retrieval & End-to-End Latency",
            [
                {"expr": "sum by (stage) (rag_drift_simulation_retrieval_duration_seconds_sum) / (sum by (stage) (rag_drift_simulation_retrieval_duration_seconds_count) > 0)", "legendFormat": "Avg Retrieval (s): {{stage}}", "refId": "A"},
                {"expr": "sum by (stage) (rag_drift_simulation_query_duration_seconds_sum) / (sum by (stage) (rag_drift_simulation_query_duration_seconds_count) > 0)", "legendFormat": "Avg Total (s): {{stage}}", "refId": "B"},
            ],
            x=8, y=y, w=8, h=8, unit="s",
        ),
        # Panel 11: Groundedness by drift category
        _bargauge(
            11,
            "Groundedness Score by Drift Category",
            [{"expr": "rag_drift_simulation_groundedness", "legendFormat": "{{drift_type}}", "refId": "A"}],
            x=16, y=y, w=8, h=8, unit="percentunit", min_v=0.0, max_v=1.0,
            thresholds=[{"color": "red", "value": None}, {"color": "yellow", "value": 0.45}, {"color": "green", "value": 0.70}],
        ),
    ])
    y += 8

    # Row 5: Complexity, Input Quality, Baseline vs Current & Category Comparison
    panels.append(_row(500, "5. Complexity, Input Quality, Baseline vs Current & Category Comparison", y))
    y += 1
    panels.extend([
        # Panel 14: Query complexity distribution
        _bargauge(
            14,
            "Normalized Query Complexity Score by Drift Category",
            [{"expr": "rag_drift_simulation_query_complexity", "legendFormat": "{{drift_type}}", "refId": "A"}],
            x=0, y=y, w=8, h=8, unit="percentunit", min_v=0.0, max_v=1.0,
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 0.35}, {"color": "orange", "value": 0.55}, {"color": "red", "value": 0.75}],
        ),
        # Panel 15: Input-quality failures
        _bargauge(
            15,
            "Input-Quality Failures & Quality Scores by Category",
            [
                {"expr": "rag_drift_simulation_input_quality_failures_total", "legendFormat": "Failures: {{drift_type}}", "refId": "A"},
            ],
            x=8, y=y, w=8, h=8, unit="short", min_v=0.0,
            thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 1}, {"color": "orange", "value": 3}, {"color": "red", "value": 5}],
        ),
        # Panel 16: Baseline vs Current distribution
        _bargauge(
            16,
            "Stage-1 Baseline vs Current Cumulative Drift Metrics",
            [
                {"expr": 'rag_drift_simulation_baseline_vs_current{metric!="query_length_words"}', "legendFormat": "{{metric}} ({{split}})", "refId": "A"},
            ],
            x=16, y=y, w=8, h=8, unit="short", min_v=0.0,
        ),
    ])
    y += 8

    # Panel 17: Drift Category Comparison Table
    panels.append({
        "datasource": _ds(),
        "fieldConfig": {"defaults": {"custom": {"align": "auto"}}},
        "gridPos": {"h": 9, "w": 24, "x": 0, "y": y},
        "id": 17,
        "options": {"cellHeight": "sm", "footer": {"show": False}, "showHeader": True},
        "targets": [
            {"datasource": _ds(), "expr": "rag_drift_simulation_topic_distribution", "format": "table", "instant": True, "refId": "A"},
            {"datasource": _ds(), "expr": "rag_drift_simulation_groundedness", "format": "table", "instant": True, "refId": "B"},
            {"datasource": _ds(), "expr": "rag_drift_simulation_embedding_distance_avg", "format": "table", "instant": True, "refId": "C"},
            {"datasource": _ds(), "expr": "rag_drift_simulation_retrieval_similarity_avg", "format": "table", "instant": True, "refId": "D"},
            {"datasource": _ds(), "expr": "rag_drift_simulation_query_complexity", "format": "table", "instant": True, "refId": "E"},
            {"datasource": _ds(), "expr": "rag_drift_simulation_input_quality_score", "format": "table", "instant": True, "refId": "F"},
        ],
        "transformations": [
            {"id": "merge", "options": {}},
            {
                "id": "organize",
                "options": {
                    "excludeByName": {"Time": True, "__name__": True, "application": True, "environment": True, "instance": True, "job": True},
                    "renameByName": {
                        "drift_type": "Drift Category",
                        "Value #A": "Queries Executed",
                        "Value #B": "Groundedness",
                        "Value #C": "Embedding Distance",
                        "Value #D": "Retrieval Similarity",
                        "Value #E": "Complexity",
                        "Value #F": "Input Quality",
                    },
                },
            },
        ],
        "title": "Drift Category Comparison Matrix (All 12 Categories)",
        "type": "table",
    })

    return {
        "annotations": {"list": []},
        "editable": True,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 1,
        "id": None,
        "links": [],
        "panels": panels,
        "refresh": "15s",
        "schemaVersion": 39,
        "tags": ["rvce", "mlops", "phase3", "rag-drift", "azure"],
        "templating": {"list": []},
        "time": {"from": "now-3h", "to": "now"},
        "timepicker": {},
        "timezone": "",
        "title": "RAG Drift Monitoring — Azure",
        "uid": "rag-drift-monitoring-azure",
        "version": 1,
    }


def main() -> None:
    dash = build_dashboard()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(dash, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    data_panels = [p for p in dash["panels"] if p.get("type") != "row"]
    print(f"Generated {OUT_PATH} | UID={dash['uid']} | Title={dash['title']} | Panels={len(data_panels)} (+{len(dash['panels'])-len(data_panels)} rows)")


if __name__ == "__main__":
    main()
