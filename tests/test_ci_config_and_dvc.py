"""Isolated CI tests validating project configs, DVC metadata, datasets, and repo hygiene.

Runs on clean GitHub-hosted runners with zero production corpus, Qdrant disk data,
MLflow production store, or GGUF model weights.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent


def test_core_yaml_configs_are_valid():
    yaml_files = [
        ROOT / "config" / "settings.yaml",
        ROOT / "config" / "sources.yaml",
        ROOT / "config" / "embedding_config.yaml",
        ROOT / "params.yaml",
        ROOT / "dvc.yaml",
        ROOT / "dvc.lock",
        ROOT / "monitoring" / "prometheus" / "prometheus.yml",
        ROOT / "monitoring" / "prometheus" / "alerts.yml",
        ROOT / "monitoring" / "drift" / "drift_config.yaml",
        ROOT / "docker-compose.yml",
    ]
    for path in yaml_files:
        assert path.exists(), f"Required configuration file missing: {path}"
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict) and parsed, f"Invalid or empty YAML: {path}"


def test_embedding_and_params_consistency():
    emb_cfg = yaml.safe_load((ROOT / "config" / "embedding_config.yaml").read_text(encoding="utf-8"))
    params = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))

    assert emb_cfg["embedding"]["selected_model"] == "BAAI/bge-small-en-v1.5"
    assert params["embeddings"]["model_name"] == "BAAI/bge-small-en-v1.5"
    assert int(params["embeddings"]["dimensions"]) == 384
    assert int(emb_cfg["vector_store"]["dimension"]) == 384
    assert int(params["retrieval"]["rrf_k"]) == 60


def test_prometheus_alerts_include_river_drift_rule():
    alerts = yaml.safe_load((ROOT / "monitoring" / "prometheus" / "alerts.yml").read_text(encoding="utf-8"))
    rule_names = {
        rule["alert"]
        for group in alerts.get("groups", [])
        for rule in group.get("rules", [])
    }
    expected = {
        "BackendServiceUnavailable",
        "HighHttpServerErrorRate",
        "HighP95Latency",
        "RAGGenerationFailuresDetected",
        "RiverStatisticalDriftDetected",
    }
    assert expected.issubset(rule_names), f"Missing Prometheus alert rules: {expected - rule_names}"


def test_grafana_dashboards_are_valid_json():
    dashboards_dir = ROOT / "monitoring" / "grafana" / "dashboards"
    files = sorted(dashboards_dir.glob("*.json"))
    assert len(files) >= 2, "Expected MLOps and Phase-3 drift Grafana dashboards"
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        assert data.get("uid"), f"Dashboard missing uid: {f.name}"
        assert data.get("panels"), f"Dashboard has no panels: {f.name}"


def test_dvc_configuration_and_tracked_files_are_safe():
    dvc_config_path = ROOT / ".dvc" / "config"
    assert dvc_config_path.exists(), ".dvc/config missing"
    dvc_cfg_text = dvc_config_path.read_text(encoding="utf-8")
    # Ensure no credentials or secret tokens are hardcoded in .dvc/config
    for forbidden in ("secret_access_key", "access_key_id", "password", "token =", "gdrive_client_secret"):
        assert forbidden not in dvc_cfg_text.lower(), f"Potential credential found in .dvc/config: {forbidden}"

    dvc_yaml = yaml.safe_load((ROOT / "dvc.yaml").read_text(encoding="utf-8"))
    dvc_lock = yaml.safe_load((ROOT / "dvc.lock").read_text(encoding="utf-8"))
    assert set(dvc_yaml["stages"].keys()) == {"normalize", "chunk", "evaluate_retrieval"}
    assert set(dvc_lock["stages"].keys()) == {"normalize", "chunk", "evaluate_retrieval"}

    # Verify tracked .dvc file metadata integrity (valid 32-hex MD5 + positive size)
    cache_dvc = yaml.safe_load(
        (ROOT / "data" / "embeddings" / "cache" / "embedding_cache.db.dvc").read_text(encoding="utf-8")
    )
    out = cache_dvc["outs"][0]
    assert re.fullmatch(r"[0-9a-f]{32}", out["md5"]), f"Invalid MD5 in embedding_cache.db.dvc: {out['md5']}"
    assert int(out["size"]) > 0
    assert out["path"] == "embedding_cache.db"


def test_benchmark_40_dataset_integrity_without_prod_corpus():
    csv_path = ROOT / "data" / "benchmark" / "benchmark_40.csv"
    json_path = ROOT / "data" / "benchmark" / "benchmark_40.json"
    assert csv_path.exists() and json_path.exists()

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    jdata = json.loads(json_path.read_text(encoding="utf-8"))
    jitems = jdata["questions"] if isinstance(jdata, dict) else jdata

    assert len(rows) == 40
    assert len(jitems) == 40
    assert len({r["question_id"] for r in rows}) == 40
    assert len({r["category"] for r in rows}) == 8
    assert all(r["verification_status"] == "verified" for r in rows)


def test_phase3_drift_query_bank_integrity():
    bank_path = ROOT / "monitoring" / "drift" / "drift_query_bank.json"
    assert bank_path.exists()
    bank = json.loads(bank_path.read_text(encoding="utf-8"))
    questions = bank["questions"]
    assert len(questions) == 96, f"Expected 96 drift queries, found {len(questions)}"

    by_cat: dict[str, int] = {}
    q_ids = set()
    for q in questions:
        assert q["question_id"] and q["query"] and q["category"] and q["severity"]
        q_ids.add(q["question_id"])
        by_cat[q["category"]] = by_cat.get(q["category"], 0) + 1
    assert len(q_ids) == 96
    assert len(by_cat) == 12
    assert all(cnt == 8 for cnt in by_cat.values()), f"Unbalanced drift categories: {by_cat}"


def test_gitignore_protects_secrets_and_heavy_artifacts():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (".env", "*.pem", "*.key", "models/*.gguf", "data/vector_store/", "mlruns/"):
        assert pattern in gitignore, f"Security/hygiene pattern missing from .gitignore: {pattern}"
