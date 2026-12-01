"""
Automated Unit & Integration Tests for the DPDP Privacy & Governance Centre.

Verifies:
  1. Privacy notice & data inventory endpoints (public transparency).
  2. Authentication & RBAC enforcement (401 unauthenticated, 403 unauthorized roles,
     cross-principal isolation).
  3. Affirmative consent workflow (notice acknowledgement required, non-consent
     legal basis rejection, consent withdrawal, persistent history).
  4. Data Principal rights workflows (Access export, Correction profile update,
     Scoped Erasure preserving shared institutional corpus).
  5. Children's Data Protection & synthetic Verifiable Parental Consent RBAC.
  6. Grievance submission & DPO officer resolution.
  7. Simulated security incident logging & status progression.
  8. Immutable audit trail (SQLite triggers block UPDATE/DELETE + SHA-256 hash chain).
  9. Zero PII leakage in Prometheus aggregate DPDP metrics and zero secrets in /security.
 10. Original chatbot static UI integration (DPDP button & script mounted cleanly).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def isolated_client(tmp_path, monkeypatch):
    """Creates an isolated temporary DPDP SQLite database for deterministic testing."""
    db_file = tmp_path / "test_dpdp_governance.db"
    monkeypatch.setenv("DPDP_GOVERNANCE_DB_PATH", str(db_file))

    from src.governance import database as gov_db
    gov_db._INITIALIZED_PATHS.clear()
    gov_db.init_governance_db(db_file, force=True)

    from src.api.app import app
    client = TestClient(app)
    yield client, db_file


def _login_demo(client: TestClient, username: str) -> dict[str, str]:
    res = client.post("/governance/auth/demo-login", json={"username": username})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_public_notice_inventory_security_and_status(isolated_client):
    client, _ = isolated_client

    notice = client.get("/governance/privacy-notice")
    assert notice.status_code == 200
    n_data = notice.json()
    assert n_data["version"] == "1.0.0"
    assert len(n_data["processing_purposes"]) >= 4
    assert "phased" in n_data["disclaimer"].lower() or "phases" in n_data["disclaimer"].lower()

    inv = client.get("/governance/data-inventory")
    assert inv.status_code == 200
    i_data = inv.json()
    assert i_data["total_categories"] >= 8
    assert any("rvce_campus_knowledge" in item["storage_location"] for item in i_data["items"])

    sec = client.get("/governance/security")
    assert sec.status_code == 200
    s_text = sec.text
    # Ensure zero real secret prefixes ever leak
    assert "sk-proj-" not in s_text
    assert "lsv2_pt_" not in s_text
    assert sec.json()["audit_chain_verification"]["intact"] is True

    st = client.get("/governance/status")
    assert st.status_code == 200
    assert st.json()["database_available"] is True
    assert st.json()["audit_chain_intact"] is True


def test_authentication_and_rbac_enforcement(isolated_client):
    client, _ = isolated_client

    # Unauthenticated access to protected endpoints must return 401
    for method, path in [
        ("GET", "/governance/consent/history"),
        ("GET", "/governance/rights/requests"),
        ("GET", "/governance/audit"),
        ("GET", "/governance/grievances"),
        ("GET", "/governance/incidents"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} should require auth"

    # Student (data_principal) cannot log security incidents or resolve grievances (403)
    student_headers = _login_demo(client, "student_demo")
    inc_resp = client.post(
        "/governance/incidents",
        headers=student_headers,
        json={
            "category": "Drill",
            "title": "Unauthorized Student Attempt",
            "severity": "low",
            "response_actions": "Blocked by RBAC",
        },
    )
    assert inc_resp.status_code == 403

    # Student cannot submit parental consent (403)
    pc_resp = client.post(
        "/governance/children-protection/parental-consent",
        headers=student_headers,
        json={
            "synthetic_minor_ref": "SYNTHETIC-TEST-01",
            "confirm_synthetic_only": True,
        },
    )
    assert pc_resp.status_code == 403


def test_consent_lifecycle_and_legal_basis_guard(isolated_client):
    client, _ = isolated_client
    student_headers = _login_demo(client, "student_demo")

    # Reject consent for non-consent legal basis (institutional public Q&A)
    bad_basis = client.post(
        "/governance/consent",
        headers=student_headers,
        json={
            "purpose_code": "campus_qa_institutional",
            "notice_version": "1.0.0",
            "notice_acknowledged": True,
            "affirmative_consent": True,
        },
    )
    assert bad_basis.status_code == 400

    # Reject consent without Privacy Notice acknowledgement
    no_notice = client.post(
        "/governance/consent",
        headers=student_headers,
        json={
            "purpose_code": "personalized_profile_context",
            "notice_version": "1.0.0",
            "notice_acknowledged": False,
            "affirmative_consent": True,
        },
    )
    assert no_notice.status_code == 400

    # Grant affirmative consent
    granted = client.post(
        "/governance/consent",
        headers=student_headers,
        json={
            "purpose_code": "personalized_profile_context",
            "notice_version": "1.0.0",
            "notice_acknowledged": True,
            "affirmative_consent": True,
        },
    )
    assert granted.status_code == 200
    consent_id = granted.json()["consent_id"]
    assert granted.json()["status"] == "granted"
    assert granted.json()["notice_version"] == "1.0.0"

    # Cross-principal withdrawal must be forbidden (403)
    guardian_headers = _login_demo(client, "guardian_demo")
    cross = client.post(
        "/governance/consent/withdraw",
        headers=guardian_headers,
        json={"consent_id": consent_id},
    )
    assert cross.status_code == 403

    # Principal withdraws own consent
    withdrawn = client.post(
        "/governance/consent/withdraw",
        headers=student_headers,
        json={"consent_id": consent_id, "reason": "Testing withdrawal"},
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"
    assert withdrawn.json()["withdrawn_at"] is not None


def test_rights_access_correction_and_scoped_erasure(isolated_client):
    client, _ = isolated_client
    student_headers = _login_demo(client, "student_demo")

    # 1. Grant consent first so erasure verifies auto-withdrawal
    client.post(
        "/governance/consent",
        headers=student_headers,
        json={
            "purpose_code": "quality_feedback_logging",
            "notice_version": "1.0.0",
            "notice_acknowledged": True,
            "affirmative_consent": True,
        },
    )

    # 2. Access request
    acc = client.post("/governance/rights/access", headers=student_headers, json={"details": "Full summary"})
    assert acc.status_code == 200
    assert acc.json()["request_id"].startswith("REQ-ACC-")
    assert acc.json()["status"] == "completed"
    assert acc.json()["data_export"]["consent_records_count"] == 1

    # 3. Correction request
    cor = client.post(
        "/governance/rights/correction",
        headers=student_headers,
        json={"department": "Computer Science & Engineering", "semester": "7th Semester"},
    )
    assert cor.status_code == 200
    assert cor.json()["request_id"].startswith("REQ-COR-")
    me = client.get("/governance/auth/me", headers=student_headers).json()
    assert me["profile"]["department"] == "Computer Science & Engineering"
    assert me["profile"]["semester"] == "7th Semester"

    # 4. Scoped erasure request
    era = client.post(
        "/governance/rights/erasure",
        headers=student_headers,
        json={"reason": "Demo erasure test", "confirm_scoped_erasure": True},
    )
    assert era.status_code == 200
    assert era.json()["request_id"].startswith("REQ-ERA-")
    assert "SCOPED_ERASURE_COMPLETED" in era.json()["erasure_scope_result"]
    assert "10,009" in era.json()["erasure_scope_result"]

    me_after = client.get("/governance/auth/me", headers=student_headers).json()
    assert me_after["profile"]["profile_status"] == "erased_anonymized"

    # Verify all 3 rights requests appear in tracker
    tracker = client.get("/governance/rights/requests", headers=student_headers).json()
    assert len(tracker["requests"]) == 3


def test_grievance_parental_consent_and_simulated_incident_workflows(isolated_client):
    client, _ = isolated_client
    student_headers = _login_demo(client, "student_demo")
    dpo_headers = _login_demo(client, "dpo_demo")
    sec_headers = _login_demo(client, "secadmin_demo")
    guardian_headers = _login_demo(client, "guardian_demo")

    # Grievance submission & DPO resolution
    g = client.post(
        "/governance/grievances",
        headers=student_headers,
        json={
            "category": "Consent & Notice Clarification",
            "subject": "Clarify retention duration",
            "description": "Please confirm how long optional preferences are retained.",
        },
    )
    assert g.status_code == 200
    ref = g.json()["grievance_ref"]
    assert ref.startswith("GRV-")

    resolved = client.post(
        f"/governance/grievances/{ref}/resolve",
        headers=dpo_headers,
        json={"status": "resolved", "resolution_notes": "Clarified retention policy per Notice v1.0.0."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    # Guardian records synthetic parental consent
    pc = client.post(
        "/governance/children-protection/parental-consent",
        headers=guardian_headers,
        json={
            "synthetic_minor_ref": "SYNTHETIC-U18-TEST",
            "confirm_synthetic_only": True,
        },
    )
    assert pc.status_code == 200
    assert pc.json()["status"] == "verified"

    # Security Admin logs & resolves simulated incident
    inc = client.post(
        "/governance/incidents",
        headers=sec_headers,
        json={
            "category": "Access Drill",
            "title": "Synthetic token replay test",
            "severity": "medium",
            "response_actions": "Revoked test session token immediately.",
        },
    )
    assert inc.status_code == 200
    inc_id = inc.json()["incident_id"]
    assert "[SIMULATED]" in inc.json()["title"]

    upd = client.patch(
        f"/governance/incidents/{inc_id}",
        headers=sec_headers,
        json={"investigation_status": "resolved"},
    )
    assert upd.status_code == 200
    assert upd.json()["investigation_status"] == "resolved"


def test_audit_immutability_triggers_and_hash_chain(isolated_client):
    client, db_file = isolated_client
    dpo_headers = _login_demo(client, "dpo_demo")

    audit = client.get("/governance/audit?limit=50", headers=dpo_headers).json()
    assert audit["chain_verification"]["intact"] is True
    assert audit["chain_verification"]["immutability_triggers_active"] is True
    assert len(audit["events"]) >= 2

    # Directly attempt unauthorized SQLite UPDATE and DELETE on audit_logs -> MUST ABORT
    conn = sqlite3.connect(str(db_file))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute("UPDATE audit_logs SET result = 'error' WHERE seq_id = 1")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute("DELETE FROM audit_logs WHERE seq_id = 1")
    finally:
        conn.close()


def test_prometheus_dpdp_metrics_zero_pii_and_frontend_integration(isolated_client):
    client, _ = isolated_client
    _login_demo(client, "student_demo")

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    body = metrics_resp.text

    for expected_metric in (
        "dpdp_rights_requests_total",
        "dpdp_consent_records_total",
        "dpdp_erasure_workflows_total",
        "dpdp_grievances_total",
        "dpdp_security_incidents_total",
        "dpdp_audit_events_total",
        "dpdp_audit_chain_intact",
    ):
        assert expected_metric in body

    # Strict Zero-PII check on Prometheus exposition
    assert "student.demo@rvce-demo.edu.in" not in body
    assert "Aarav Sharma" not in body
    assert "usr_student_demo" not in body

    # Verify original chatbot UI integrates DPDP button and script
    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "DPDP Privacy &amp; Governance" in index_resp.text
    assert "/static/dpdp_governance.js" in index_resp.text

    js_resp = client.get("/static/dpdp_governance.js")
    assert js_resp.status_code == 200
    assert "DPDP Privacy &amp; Governance Centre" in js_resp.text
