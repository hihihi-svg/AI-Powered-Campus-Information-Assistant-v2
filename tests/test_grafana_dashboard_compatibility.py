"""
Standalone Grafana Dashboard JSON Compatibility Tests for Section E and ALL River Drift Panels.
Uses only Python stdlib so it runs in both lightweight CI and full backend environments.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIMARY_DASHBOARD = ROOT / "monitoring" / "grafana" / "dashboards" / "rvce_mlops_monitoring.json"
HANDOFF_DASHBOARD = ROOT / "deployment_handoff" / "config" / "application_config" / "rvce_mlops_monitoring.json"
ALERTS_YML = ROOT / "monitoring" / "prometheus" / "alerts.yml"


def test_grafana_section_e_panels_query_valid_error_metrics():
    data = json.loads(PRIMARY_DASHBOARD.read_text(encoding="utf-8"))
    assert data["uid"] == "rvce-mlops-rag-monitor"
    panels = {p["id"]: p for p in data["panels"] if "id" in p}

    p24 = " ".join(t["expr"] for t in panels[24]["targets"])
    assert "http_client_errors_total" in p24
    assert "rate(http_client_errors_total[5m])" in p24

    p25 = " ".join(t["expr"] for t in panels[25]["targets"])
    assert "http_server_errors_total" in p25
    assert "backend_exceptions_total" in p25

    p26 = " ".join(t["expr"] for t in panels[26]["targets"])
    assert "rag_pipeline_errors_total" in p26
    assert "rag_generation_errors_total" in p26
    assert "rag_retrieval_errors_total" in p26
    assert "llm_timeout_errors_total" in p26


def test_grafana_all_river_drift_panels_and_alerts_consistent():
    data = json.loads(PRIMARY_DASHBOARD.read_text(encoding="utf-8"))
    panels = {p["id"]: p for p in data["panels"] if "id" in p}

    # Section F core River panels (27-36)
    assert "rag_drift_queries_observed_total" in panels[27]["targets"][0]["expr"]
    assert "rag_drift_detected_total" in panels[28]["targets"][0]["expr"]
    assert "rag_drift_detector_status == 1" in panels[29]["targets"][0]["expr"]
    assert "rag_drift_detector_status == 0" in panels[30]["targets"][0]["expr"]
    assert "rag_drift_last_detection_timestamp" in panels[31]["targets"][0]["expr"]
    assert "rag_drift_detector_errors_total" in panels[32]["targets"][0]["expr"]
    assert "by (detector)" in panels[33]["targets"][0]["expr"]
    assert "by (feature)" in panels[34]["targets"][0]["expr"]
    assert "query_char_len" in panels[35]["targets"][0]["expr"]
    assert "query_word_len" in panels[35]["targets"][0]["expr"]
    assert "keyword_count" in panels[36]["targets"][0]["expr"]
    assert "category_index" in panels[36]["targets"][0]["expr"]

    # Section F 3-phase controlled drift panels (79-84) use scalar max(...) to prevent duplicate stat tiles
    assert panels[79]["targets"][0]["expr"].startswith("max(drift_queries_processed_total")
    assert panels[80]["targets"][0]["expr"].startswith("max(drift_events_total")
    assert panels[81]["targets"][0]["expr"].startswith("max(drift_detector_observations_total")
    assert panels[82]["targets"][0]["expr"].startswith("max(drift_simulation_batches_total")
    assert "drift_phase_mean_query_words" in panels[83]["targets"][0]["expr"]
    assert "drift_events_total" in panels[84]["targets"][0]["expr"]

    # Section K drift/retrain panels (66 & 68)
    assert panels[66]["targets"][0]["expr"].startswith("max(rag_improvement_retrain_signal)")
    assert "rag_drift_detected_total" in panels[68]["targets"][1]["expr"]

    # Both dashboard copies are byte-for-byte equivalent
    handoff = json.loads(HANDOFF_DASHBOARD.read_text(encoding="utf-8"))
    assert handoff == data

    # Prometheus River alert rule exists
    alerts_text = ALERTS_YML.read_text(encoding="utf-8")
    assert "RiverStatisticalDriftDetected" in alerts_text
    assert "rag_drift_detected_total" in alerts_text

