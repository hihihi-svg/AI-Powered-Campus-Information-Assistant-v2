"""Automated verification suite for the Unified 40-Question RAG Benchmark
and Controlled 3-Phase River Drift Detection Pipeline.

Covers all 15 verification requirements:
  1. Benchmark dataset contains exactly 40 questions
  2. No duplicate questions exist
  3. All required fields are present and non-empty
  4. All source_chunk_ids exist in data/chunks/campus_chunks.jsonl & excerpts verify
  5. CSV and JSON dataset files stay completely consistent
  6. Benchmark runner works cleanly on a subset & respects drift-isolation flags
  7. Benchmark output CSV, summary JSON, and report MD are generated cleanly
  8. Baseline drift ingestion dataset & results complete without errors
  9. Normal replay ingestion dataset & results complete without errors
 10. Controlled shifted-query simulation is clearly labelled synthetic
 11. Drift observations CSV, summary JSON, and report MD are generated cleanly
 12. Prometheus /metrics exposes benchmark & drift metrics with zero PII
 13. Grafana dashboard JSON is valid and contains updated Section F & G panels
 14. Existing FastAPI, DPDP Governance, and River Drift routes remain intact
 15. Benchmark traffic does not contaminate production River drift state
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_CSV = ROOT / "data" / "benchmark" / "benchmark_40.csv"
BENCHMARK_JSON = ROOT / "data" / "benchmark" / "benchmark_40.json"
CHUNKS_JSONL = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
DRIFT_DIR = ROOT / "data" / "drift"
RESULTS_BENCH_DIR = ROOT / "results" / "benchmark"
RESULTS_DRIFT_DIR = ROOT / "results" / "drift"
GRAFANA_DASHBOARD = ROOT / "monitoring" / "grafana" / "dashboards" / "rvce_mlops_monitoring.json"

REQUIRED_COLUMNS = [
    "question_id",
    "category",
    "question",
    "reference_answer",
    "expected_keywords",
    "source_document",
    "source_chunk_ids",
    "source_excerpt",
    "difficulty",
    "answer_type",
    "verification_status",
    "dataset_version",
]


def _read_benchmark_csv() -> list[dict[str, str]]:
    with BENCHMARK_CSV.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _read_benchmark_json() -> dict:
    with BENCHMARK_JSON.open("r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# 1-5: Benchmark Dataset Integrity & Corpus Provenance Tests
# ---------------------------------------------------------------------------

def test_01_benchmark_contains_exactly_40_questions():
    assert BENCHMARK_CSV.exists(), "data/benchmark/benchmark_40.csv missing"
    rows = _read_benchmark_csv()
    assert len(rows) == 40, f"Expected 40 questions, found {len(rows)}"


def test_02_no_duplicate_questions_or_ids():
    rows = _read_benchmark_csv()
    q_ids = [r["question_id"].strip() for r in rows]
    q_texts = [" ".join(r["question"].lower().split()) for r in rows]
    assert len(set(q_ids)) == 40, "Duplicate question_id found"
    assert len(set(q_texts)) == 40, "Duplicate question text found"


def test_03_all_required_fields_present_and_non_empty():
    rows = _read_benchmark_csv()
    assert list(rows[0].keys()) == REQUIRED_COLUMNS
    categories: dict[str, int] = {}
    for row in rows:
        for col in REQUIRED_COLUMNS:
            assert (row.get(col) or "").strip() != "", (
                f"Empty required column {col!r} in {row.get('question_id')}"
            )
        assert row["verification_status"] == "verified"
        categories[row["category"]] = categories.get(row["category"], 0) + 1
    assert len(categories) == 8, f"Expected 8 balanced categories, got {len(categories)}"
    assert all(cnt == 5 for cnt in categories.values()), f"Unbalanced categories: {categories}"


def test_04_source_references_map_to_real_corpus_chunks():
    assert CHUNKS_JSONL.exists(), "data/chunks/campus_chunks.jsonl missing"
    chunk_texts: dict[str, str] = {}
    with CHUNKS_JSONL.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            cid = rec.get("chunk_id")
            if cid:
                chunk_texts[cid] = " ".join((rec.get("text") or rec.get("content") or "").split()).lower()

    rows = _read_benchmark_csv()
    for row in rows:
        cids = [c.strip() for c in row["source_chunk_ids"].split(";") if c.strip()]
        assert len(cids) >= 1
        combined_text = ""
        for cid in cids:
            assert cid in chunk_texts, f"{row['question_id']} references missing chunk_id {cid}"
            combined_text += " " + chunk_texts[cid]
        excerpt_norm = " ".join(row["source_excerpt"].split()).lower()
        assert excerpt_norm[:60] in combined_text, (
            f"{row['question_id']} excerpt does not match referenced corpus chunks"
        )


def test_05_csv_and_json_datasets_are_consistent():
    assert BENCHMARK_JSON.exists(), "data/benchmark/benchmark_40.json missing"
    csv_rows = _read_benchmark_csv()
    json_data = _read_benchmark_json()
    json_rows = json_data.get("questions", [])
    assert json_data.get("total_questions") == 40
    assert len(json_rows) == len(csv_rows) == 40

    for c_row, j_row in zip(csv_rows, json_rows):
        assert c_row["question_id"] == j_row["question_id"]
        assert c_row["category"] == j_row["category"]
        assert c_row["question"] == j_row["question"]
        assert c_row["reference_answer"] == j_row["reference_answer"]
        assert c_row["source_document"] == j_row["source_document"]
        assert c_row["source_excerpt"] == j_row["source_excerpt"]
        assert c_row["difficulty"] == j_row["difficulty"]
        assert c_row["answer_type"] == j_row["answer_type"]
        assert c_row["verification_status"] == j_row["verification_status"]
        assert c_row["dataset_version"] == j_row["dataset_version"]
        assert [k.strip() for k in c_row["expected_keywords"].split(";")] == j_row["expected_keywords"]
        assert [c.strip() for c in c_row["source_chunk_ids"].split(";")] == j_row["source_chunk_ids"]


# ---------------------------------------------------------------------------
# 6-7: Benchmark Runner & Output Artifact Tests
# ---------------------------------------------------------------------------

def test_06_benchmark_runner_subset_smoke_and_isolation(tmp_path: Path):
    from src.benchmark.runner import run_benchmark

    captured_payloads: list[dict] = []

    def fake_post(url: str, payload: dict, timeout: float = 240.0) -> dict:
        captured_payloads.append(payload)
        return {
            "query": payload["query"],
            "answer": "Dr. K.N. Subramanya (principal@rvce.edu.in) and Dr. K.S Geetha (viceprincipal@rvce.edu.in).",
            "is_grounded": True,
            "citation_precision": 1.0,
            "citations": ["[1]"],
            "verified_citations": ["[1]"],
            "unverified_citations": [],
            "retrieved_chunk_count": 5,
            "retrieved_doc_ids": ["doc_rvcesite_85c846dcd704", "doc_rvcesite_02f77c92d894"],
            "retrieved_chunk_ids": ["chk_doc_rvcesite_85c846dcd704_001", "chk_doc_rvcesite_02f77c92d894_001"],
            "retrieval_context": ["Dr. K.N. Subramanya Principal principal@rvce.edu.in Dr. K.S Geetha viceprincipal@rvce.edu.in"],
            "model": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
            "provider": "llama_cpp",
            "latency_seconds": 1.25,
            "retrieval_latency_seconds": 0.15,
            "generation_latency_seconds": 1.10,
            "traffic_type": payload.get("traffic_type", "benchmark"),
        }

    with patch("src.benchmark.runner._http_post_json", side_effect=fake_post):
        summary = run_benchmark(
            api_url="http://127.0.0.1:8000",
            dataset_path=BENCHMARK_CSV,
            results_dir=tmp_path,
            top_k=5,
            limit=2,
            log_mlflow=False,
        )

    assert summary["total_questions"] == 2
    assert summary["completed_questions"] == 2
    assert summary["failed_questions"] == 0
    assert all(p.get("skip_drift_monitoring") is True for p in captured_payloads)
    assert all(p.get("traffic_type") == "benchmark" for p in captured_payloads)
    assert (tmp_path / "benchmark_results.csv").exists()
    assert (tmp_path / "benchmark_summary.json").exists()
    assert (tmp_path / "benchmark_report.md").exists()


def test_07_benchmark_outputs_schema_when_present():
    summary_path = RESULTS_BENCH_DIR / "benchmark_summary.json"
    csv_path = RESULTS_BENCH_DIR / "benchmark_results.csv"
    md_path = RESULTS_BENCH_DIR / "benchmark_report.md"
    if not summary_path.exists():
        pytest.skip("Full benchmark run not executed yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["total_questions"] == 40
    assert summary["completed_questions"] >= 1
    assert csv_path.exists() and csv_path.stat().st_size > 100
    assert md_path.exists() and md_path.stat().st_size > 100


# ---------------------------------------------------------------------------
# 8-11: Controlled 3-Phase Drift Datasets & Outputs Tests
# ---------------------------------------------------------------------------

def test_08_09_10_drift_datasets_structure_and_synthetic_labels():
    baseline_csv = DRIFT_DIR / "baseline_queries.csv"
    replay_csv = DRIFT_DIR / "normal_replay_queries.csv"
    shifted_csv = DRIFT_DIR / "shifted_queries.csv"

    for p in (baseline_csv, replay_csv, shifted_csv):
        assert p.exists(), f"Missing drift dataset: {p}"

    with baseline_csv.open("r", encoding="utf-8", newline="") as fh:
        bl = list(csv.DictReader(fh))
    with replay_csv.open("r", encoding="utf-8", newline="") as fh:
        rp = list(csv.DictReader(fh))
    with shifted_csv.open("r", encoding="utf-8", newline="") as fh:
        sh = list(csv.DictReader(fh))

    assert len(bl) == 40
    assert len(rp) == 40
    assert len(sh) == 40
    assert all(r["traffic_type"] == "baseline" and r["is_synthetic"] == "false" for r in bl)
    assert all(r["traffic_type"] == "normal_replay" and r["is_synthetic"] == "false" for r in rp)
    assert all(r["traffic_type"] == "drift_simulation" and r["is_synthetic"] == "true" for r in sh)
    assert [r["question"] for r in bl] == [r["question"] for r in rp]


def test_11_drift_outputs_and_reports_generated():
    obs_csv = RESULTS_DRIFT_DIR / "drift_observations.csv"
    sum_json = RESULTS_DRIFT_DIR / "drift_summary.json"
    rep_md = RESULTS_DRIFT_DIR / "drift_report.md"
    bl_snap = RESULTS_DRIFT_DIR / "baseline_snapshot.json"

    assert obs_csv.exists(), "results/drift/drift_observations.csv missing"
    assert sum_json.exists(), "results/drift/drift_summary.json missing"
    assert rep_md.exists(), "results/drift/drift_report.md missing"
    assert bl_snap.exists(), "results/drift/baseline_snapshot.json missing"

    summary = json.loads(sum_json.read_text(encoding="utf-8"))
    assert summary["total_queries_processed"] == 120
    assert summary["phases"]["baseline"]["queries_processed"] == 40
    assert summary["phases"]["baseline"]["errors"] == 0
    assert summary["phases"]["normal_replay"]["queries_processed"] == 40
    assert summary["phases"]["normal_replay"]["errors"] == 0
    assert summary["phases"]["drift_simulation"]["queries_processed"] == 40
    assert summary["phases"]["drift_simulation"]["is_synthetic"] is True
    assert summary["phases"]["drift_simulation"]["errors"] == 0

    with obs_csv.open("r", encoding="utf-8", newline="") as fh:
        obs_rows = list(csv.DictReader(fh))
    assert len(obs_rows) == 120


# ---------------------------------------------------------------------------
# 12-13: Prometheus Metrics & Grafana Dashboard Tests
# ---------------------------------------------------------------------------

def test_12_prometheus_metrics_exposed_without_pii():
    from src.monitoring.metrics import get_metrics_payload

    payload_bytes, _ = get_metrics_payload()
    text = payload_bytes.decode("utf-8")

    expected_metrics = [
        "benchmark_questions_total",
        "benchmark_questions_completed_total",
        "benchmark_evaluation_failures_total",
        "benchmark_average_correctness",
        "benchmark_average_faithfulness",
        "benchmark_average_retrieval_latency_seconds",
        "drift_queries_processed_total",
        "drift_events_total",
        "drift_detector_observations_total",
        "drift_simulation_batches_total",
    ]
    for metric_name in expected_metrics:
        assert metric_name in text, f"Prometheus metric {metric_name!r} missing from /metrics"

    # Zero PII check: no raw user email/phone/USN strings in metric labels
    assert "principal@rvce.edu.in" not in text
    assert "1RV" not in text


def test_13_grafana_dashboard_valid_and_contains_benchmark_and_drift_panels():
    if not GRAFANA_DASHBOARD.exists():
        pytest.skip("monitoring/ directory is host-mounted on Grafana container, not /app")
    data = json.loads(GRAFANA_DASHBOARD.read_text(encoding="utf-8"))
    panels = data.get("panels", [])
    ids = [p["id"] for p in panels]
    assert len(ids) == len(set(ids)), "Duplicate Grafana panel IDs detected"

    row_titles = {p["id"]: p["title"] for p in panels if p.get("type") == "row"}
    assert 600 in row_titles and "Drift Monitoring" in row_titles[600]
    assert 700 in row_titles and "Model Evaluation" in row_titles[700]
    assert 1200 in row_titles and "DPDP" in row_titles[1200]

    # Verify new benchmark & controlled drift panel IDs exist
    for expected_pid in (79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92):
        assert expected_pid in ids, f"Missing new Grafana panel ID {expected_pid}"


# ---------------------------------------------------------------------------
# 14-15: Existing Routes Intact & Benchmark Does Not Contaminate Production Drift
# ---------------------------------------------------------------------------

def test_14_15_existing_routes_and_drift_isolation():
    from src.api.app import app

    client = TestClient(app)

    # Existing DPDP Governance & River Drift routes stay intact
    gov_resp = client.get("/governance/status")
    assert gov_resp.status_code == 200

    drift_before = client.get("/drift/status")
    assert drift_before.status_code == 200
    before_obs = drift_before.json()["features"]["query_word_len"]["observations"]

    # Simulate a benchmark POST /query using mocked retriever & generator
    class _FakeRetriever:
        def retrieve(self, query, top_k=5, tracer=None):
            return [
                {
                    "chunk": {
                        "chunk_id": "chk_doc_rvcesite_85c846dcd704_001",
                        "document_id": "doc_rvcesite_85c846dcd704",
                        "content": "Dr. K.N. Subramanya Principal principal@rvce.edu.in",
                    },
                    "rrf_score": 0.9,
                }
            ]

    class _FakeGenerator:
        def generate_answer(self, query, retrieved_chunks, tracer=None):
            return {
                "answer": "Dr. K.N. Subramanya is the Principal.",
                "is_grounded": True,
                "citations": [],
                "citation_validation": {"precision": 1.0, "verified_citations": [], "unverified_citations": []},
                "generation_metadata": {"model": "mock-model", "provider": "mock"},
            }

    with patch("src.api.app.get_retriever", return_value=_FakeRetriever()), patch(
        "src.api.app.get_generator", return_value=_FakeGenerator()
    ):
        q_resp = client.post(
            "/query",
            json={
                "query": "Who is the Principal of RVCE?",
                "top_k": 5,
                "skip_drift_monitoring": True,
                "traffic_type": "benchmark",
                "benchmark_run_id": "test_run",
            },
        )
        assert q_resp.status_code == 200
        q_data = q_resp.json()
        assert q_data["traffic_type"] == "benchmark"
        assert "chk_doc_rvcesite_85c846dcd704_001" in q_data["retrieved_chunk_ids"]

    drift_after = client.get("/drift/status")
    assert drift_after.status_code == 200
    after_obs = drift_after.json()["features"]["query_word_len"]["observations"]
    assert after_obs == before_obs, (
        f"Benchmark query contaminated production drift observations: {before_obs} -> {after_obs}"
    )
