"""
Persistent SQLite Storage Layer for DPDP Privacy & Governance Centre.

Features:
  - Dedicated database at data/governance/dpdp_governance.db (WAL mode).
  - Normalized tables for users, sessions, privacy notices, consents,
    synthetic principal profiles, data-principal rights requests, parental
    consents, grievances, simulated security incidents, and immutable audit logs.
  - Database-enforced immutability triggers preventing UPDATE or DELETE on
    audit_logs, coupled with SHA-256 hash chaining for tamper detection.
  - Idempotent seeding of synthetic academic demonstration accounts & records.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_DB_LOCK = threading.RLock()
_INITIALIZED_PATHS: set[str] = set()

DEFAULT_DB_PATH = Path(os.getenv("DPDP_GOVERNANCE_DB_PATH", "data/governance/dpdp_governance.db"))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_governance_db_path() -> Path:
    return Path(os.getenv("DPDP_GOVERNANCE_DB_PATH", str(DEFAULT_DB_PATH)))


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_hex, expected_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt=salt_hex)
        return hmac.compare_digest(candidate, stored_hash)
    except Exception:
        return False


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or get_governance_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS governance_users (
    user_id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    email TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('data_principal', 'dpo', 'security_admin', 'parent_guardian')),
    age_group TEXT NOT NULL DEFAULT 'adult' CHECK(age_group IN ('adult', 'minor_synthetic_demo')),
    password_hash TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS governance_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS privacy_notices (
    version TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    effective_date TEXT NOT NULL,
    content_json TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_principal_profiles (
    principal_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    department TEXT NOT NULL,
    semester TEXT NOT NULL,
    preferred_contact TEXT NOT NULL,
    preferences_json TEXT NOT NULL DEFAULT '{}',
    profile_status TEXT NOT NULL DEFAULT 'active' CHECK(profile_status IN ('active', 'erased_anonymized')),
    is_simulated INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (principal_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS consent_records (
    consent_id TEXT PRIMARY KEY,
    principal_id TEXT NOT NULL,
    purpose_code TEXT NOT NULL,
    purpose_label TEXT NOT NULL,
    legal_basis TEXT NOT NULL,
    notice_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('granted', 'withdrawn')),
    affirmative_action INTEGER NOT NULL DEFAULT 1,
    granted_at TEXT NOT NULL,
    withdrawn_at TEXT,
    withdrawal_reason TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (principal_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS rights_requests (
    request_id TEXT PRIMARY KEY,
    principal_id TEXT NOT NULL,
    request_type TEXT NOT NULL CHECK(request_type IN ('access', 'correction', 'erasure')),
    status TEXT NOT NULL CHECK(status IN ('submitted', 'in_review', 'completed', 'rejected')),
    summary TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    resolution_notes TEXT,
    erasure_scope_result TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_by TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (principal_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS parental_consents (
    record_id TEXT PRIMARY KEY,
    synthetic_minor_ref TEXT NOT NULL,
    guardian_user_id TEXT NOT NULL,
    age_band TEXT NOT NULL,
    verification_method TEXT NOT NULL,
    purpose_scope TEXT NOT NULL,
    notice_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending_verification', 'verified', 'revoked')),
    safeguards_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    verified_at TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (guardian_user_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS grievances (
    grievance_ref TEXT PRIMARY KEY,
    principal_id TEXT NOT NULL,
    category TEXT NOT NULL,
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open', 'under_review', 'resolved')),
    resolution_notes TEXT,
    assigned_officer TEXT NOT NULL DEFAULT 'RVCE Grievance & Data Protection Officer (Demo)',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (principal_id) REFERENCES governance_users(user_id)
);

CREATE TABLE IF NOT EXISTS security_incidents (
    incident_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('low', 'medium', 'high', 'critical')),
    investigation_status TEXT NOT NULL CHECK(investigation_status IN ('detected', 'investigating', 'contained', 'resolved')),
    response_actions TEXT NOT NULL,
    board_notification_status TEXT NOT NULL,
    principal_notification_status TEXT NOT NULL,
    reported_by TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_logs (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id TEXT UNIQUE NOT NULL,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    target_record_ref TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    result TEXT NOT NULL CHECK(result IN ('success', 'denied', 'error')),
    related_request_id TEXT,
    details_sanitized TEXT NOT NULL DEFAULT '',
    prev_hash TEXT NOT NULL,
    record_hash TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS prevent_audit_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'Audit records are immutable and cannot be modified');
END;

CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'Audit records are immutable and cannot be deleted');
END;
"""


def append_audit_log(
    conn: sqlite3.Connection,
    *,
    actor_id: str,
    actor_role: str,
    action: str,
    target_record_ref: str,
    result: str = "success",
    related_request_id: Optional[str] = None,
    details_sanitized: str = "",
) -> dict[str, Any]:
    """Appends an immutable, SHA-256 hash-chained record to audit_logs."""
    with _DB_LOCK:
        row = conn.execute(
            "SELECT record_hash FROM audit_logs ORDER BY seq_id DESC LIMIT 1"
        ).fetchone()
        prev_hash = row["record_hash"] if row else "GENESIS_DPDP_RVCE_2023"
        audit_id = f"AUD-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3).upper()}"
        ts = utc_now_iso()
        canonical = "|".join([
            prev_hash,
            audit_id,
            actor_id,
            actor_role,
            action,
            target_record_ref,
            ts,
            result,
            related_request_id or "",
            details_sanitized,
        ])
        record_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        conn.execute(
            """
            INSERT INTO audit_logs (
                audit_id, actor_id, actor_role, action, target_record_ref,
                timestamp, result, related_request_id, details_sanitized,
                prev_hash, record_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_id,
                actor_id,
                actor_role,
                action,
                target_record_ref,
                ts,
                result,
                related_request_id,
                details_sanitized,
                prev_hash,
                record_hash,
            ),
        )
        return {
            "audit_id": audit_id,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "target_record_ref": target_record_ref,
            "timestamp": ts,
            "result": result,
            "related_request_id": related_request_id,
            "details_sanitized": details_sanitized,
            "record_hash": record_hash,
        }


def verify_audit_chain(conn: sqlite3.Connection) -> dict[str, Any]:
    """Verifies SHA-256 hash-chain integrity across all audit_logs records."""
    rows = conn.execute("SELECT * FROM audit_logs ORDER BY seq_id ASC").fetchall()
    expected_prev = "GENESIS_DPDP_RVCE_2023"
    for r in rows:
        if r["prev_hash"] != expected_prev:
            return {
                "intact": False,
                "checked_records": len(rows),
                "broken_at_audit_id": r["audit_id"],
            }
        canonical = "|".join([
            r["prev_hash"],
            r["audit_id"],
            r["actor_id"],
            r["actor_role"],
            r["action"],
            r["target_record_ref"],
            r["timestamp"],
            r["result"],
            r["related_request_id"] or "",
            r["details_sanitized"] or "",
        ])
        computed = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if computed != r["record_hash"]:
            return {
                "intact": False,
                "checked_records": len(rows),
                "broken_at_audit_id": r["audit_id"],
            }
        expected_prev = r["record_hash"]

    # Confirm immutability triggers exist
    triggers = {
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='audit_logs'"
        ).fetchall()
    }
    return {
        "intact": True,
        "checked_records": len(rows),
        "immutability_triggers_active": {"prevent_audit_update", "prevent_audit_delete"}.issubset(triggers),
    }


def _build_default_privacy_notice() -> dict[str, Any]:
    return {
        "version": "1.0.0",
        "effective_date": "2026-12-01",
        "title": "RVCE Campus Information Assistant — DPDP Privacy Notice",
        "statutory_basis": "Digital Personal Data Protection Act, 2023 (Section 5 Notice & Section 6/7 Processing Grounds)",
        "disclaimer": (
            "Academic Governance Demonstration: This notice and governance workflow demonstrate technical "
            "safeguards aligned with key concepts of India's DPDP Act, 2023. Provisions of the Act and Rules "
            "commence in phases as notified by the Central Government; this implementation does not constitute "
            "formal legal certification or full statutory compliance."
        ),
        "data_fiduciary": {
            "name": "RV College of Engineering (RVCE) — Campus Information Assistant Project (Academic Demo)",
            "location": "Mysuru Road, Bengaluru 560059, Karnataka, India",
            "grievance_officer": "Data Protection & Grievance Officer (Academic Demo Desk)",
            "contact_email": "dpo-demo@rvce-assistant.local",
            "response_sla": "Acknowledgement within 24 hours; target resolution within 7–30 days (subject to notified Rules).",
        },
        "personal_data_collected": [
            {
                "category": "Demo Account & Principal Profile",
                "examples": "Synthetic username, display name, academic department, semester, demo contact email",
                "required": "Only when signing into the DPDP Governance Centre (not required for anonymous campus Q&A).",
            },
            {
                "category": "Consent, Rights & Grievance Records",
                "examples": "Consent timestamps, notice versions, access/correction/erasure request logs, grievance reference IDs",
                "required": "Collected when a Data Principal submits a consent action, rights request, or grievance.",
            },
            {
                "category": "Ephemeral Chat Query Processing",
                "examples": "Question text submitted to /query for real-time retrieval and local LLM generation",
                "required": "Processed ephemerally in memory on local CPU (Qwen2.5 GGUF); raw queries are NOT stored in River drift logs or Prometheus metrics.",
            },
        ],
        "processing_purposes": [
            {
                "purpose_code": "campus_qa_institutional",
                "label": "Institutional Campus Information Retrieval & Q&A",
                "legal_basis": "Non-personal institutional knowledge / Legitimate Use (consent not required for anonymous public campus queries)",
                "consent_required": False,
            },
            {
                "purpose_code": "personalized_profile_context",
                "label": "Optional Student Profile & Department Preferences",
                "legal_basis": "Affirmative Consent (DPDP Act Section 6)",
                "consent_required": True,
            },
            {
                "purpose_code": "quality_feedback_logging",
                "label": "Optional RAG Response Quality Feedback & Evaluation",
                "legal_basis": "Affirmative Consent (DPDP Act Section 6)",
                "consent_required": True,
            },
            {
                "purpose_code": "grievance_rights_processing",
                "label": "Fulfilling Data Principal Rights, Grievances & Accountability Audit",
                "legal_basis": "Statutory Obligation / Compliance (DPDP Act Sections 8, 11–13)",
                "consent_required": False,
            },
        ],
        "processing_and_storage": {
            "inference_mode": "100% Local CPU inference using Qwen2.5-1.5B-Instruct GGUF via llama.cpp inside isolated Docker network.",
            "vector_database": "Embedded Qdrant collection 'rvce_campus_knowledge' (10,009 shared institutional campus chunks).",
            "governance_database": "Local SQLite database (data/governance/dpdp_governance.db) with WAL journaling and immutable audit triggers.",
            "observability_privacy": "Prometheus exposes strictly aggregate metrics (zero PII labels). River online drift stores only 10 numeric feature counts/latencies. LangSmith trace sanitization redacts PII regex patterns when enabled.",
        },
        "retention_summary": [
            "Ephemeral chat prompts: Processed in memory; zero server-side query history persistence.",
            "Optional principal profile & preferences: Retained until consent withdrawal or erasure request.",
            "Consent records, rights requests & immutable audit logs: Retained for accountability verification (minimum 1 year or as notified under DPDP Rules).",
            "Shared institutional campus knowledge chunks (Qdrant): Retained as institutional public records and explicitly excluded from individual personal data erasure.",
        ],
        "principal_rights_summary": [
            "Right to access information about personal data processed (Section 11)",
            "Right to correction, completion, updating, and erasure of personal data (Section 12)",
            "Right of grievance redressal (Section 13)",
            "Right to withdraw consent easily where consent is the basis of processing (Section 6(4))",
        ],
    }


DEMO_ACCOUNTS_SPEC = [
    {
        "user_id": "usr_student_demo",
        "username": "student_demo",
        "password": "DemoStudent@2026",
        "display_name": "Aarav Sharma (Demo Student)",
        "email": "student.demo@rvce-demo.edu.in",
        "role": "data_principal",
        "age_group": "adult",
        "department": "AI & Machine Learning",
        "semester": "6th Semester",
    },
    {
        "user_id": "usr_dpo_demo",
        "username": "dpo_demo",
        "password": "DemoDPO@2026",
        "display_name": "Dr. Meera Nair (Demo DPO)",
        "email": "dpo.demo@rvce-demo.edu.in",
        "role": "dpo",
        "age_group": "adult",
        "department": "Governance & Compliance Office",
        "semester": "N/A (Officer)",
    },
    {
        "user_id": "usr_secadmin_demo",
        "username": "secadmin_demo",
        "password": "DemoSecAdmin@2026",
        "display_name": "Rohan Kulkarni (Demo Security Admin)",
        "email": "secadmin.demo@rvce-demo.edu.in",
        "role": "security_admin",
        "age_group": "adult",
        "department": "Information Security Operations",
        "semester": "N/A (Admin)",
    },
    {
        "user_id": "usr_guardian_demo",
        "username": "guardian_demo",
        "password": "DemoGuardian@2026",
        "display_name": "Priya Deshmukh (Demo Parent/Guardian)",
        "email": "guardian.demo@rvce-demo.edu.in",
        "role": "parent_guardian",
        "age_group": "adult",
        "department": "Prospective Admissions (Guardian Demo)",
        "semester": "N/A (Guardian)",
    },
]


def init_governance_db(db_path: Optional[Path] = None, force: bool = False) -> Path:
    """Initializes schema, triggers, privacy notice, and idempotent synthetic demo seed."""
    path = db_path or get_governance_db_path()
    key = str(path.resolve())
    with _DB_LOCK:
        if not force and key in _INITIALIZED_PATHS and path.exists():
            return path

        conn = get_connection(path)
        try:
            conn.executescript(SCHEMA_SQL)
            now = utc_now_iso()

            # 1. Seed active Privacy Notice v1.0.0
            notice = _build_default_privacy_notice()
            conn.execute(
                """
                INSERT OR IGNORE INTO privacy_notices (version, title, effective_date, content_json, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (
                    notice["version"],
                    notice["title"],
                    notice["effective_date"],
                    json.dumps(notice, ensure_ascii=False),
                    now,
                ),
            )

            # 2. Seed synthetic demo accounts and profiles
            seeded_any = False
            for acc in DEMO_ACCOUNTS_SPEC:
                exists = conn.execute(
                    "SELECT 1 FROM governance_users WHERE user_id = ?", (acc["user_id"],)
                ).fetchone()
                if not exists:
                    seeded_any = True
                    conn.execute(
                        """
                        INSERT INTO governance_users (
                            user_id, username, display_name, email, role, age_group,
                            password_hash, is_demo, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                        """,
                        (
                            acc["user_id"],
                            acc["username"],
                            acc["display_name"],
                            acc["email"],
                            acc["role"],
                            acc["age_group"],
                            hash_password(acc["password"]),
                            now,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO data_principal_profiles (
                            principal_id, display_name, department, semester,
                            preferred_contact, preferences_json, profile_status, is_simulated, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 'active', 1, ?)
                        """,
                        (
                            acc["user_id"],
                            acc["display_name"],
                            acc["department"],
                            acc["semester"],
                            acc["email"],
                            json.dumps({"citation_mode": "detailed", "notifications": "email_demo"}),
                            now,
                        ),
                    )

            # 3. Seed synthetic breach/security incidents (strictly marked simulated)
            inc_count = conn.execute("SELECT COUNT(*) FROM security_incidents").fetchone()[0]
            if inc_count == 0:
                conn.execute(
                    """
                    INSERT INTO security_incidents (
                        incident_id, category, title, detected_at, severity,
                        investigation_status, response_actions, board_notification_status,
                        principal_notification_status, reported_by, is_simulated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        "INC-SIM-2026-001",
                        "Unauthorized API Probe (Simulated Drill)",
                        "[SIMULATED] Repeated unauthenticated access attempt on /governance/audit",
                        now,
                        "medium",
                        "contained",
                        "Automated RBAC middleware blocked request with HTTP 401; event captured in immutable hash-chained audit log.",
                        "Not Required (No personal data compromised — drill documented)",
                        "Not Required (No data principal impact)",
                        "usr_secadmin_demo",
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO security_incidents (
                        incident_id, category, title, detected_at, severity,
                        investigation_status, response_actions, board_notification_status,
                        principal_notification_status, reported_by, is_simulated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        "INC-SIM-2026-002",
                        "PII Trace Redaction Drill (Simulated)",
                        "[SIMULATED] Synthetic email pattern detected in test query and auto-redacted before tracing",
                        now,
                        "low",
                        "resolved",
                        "Verified LANGSMITH_SANITIZE_TRACES=true redacted synthetic email/phone before telemetry export; River drift recorded numeric lengths only.",
                        "Not Required (Zero unauthorized disclosure)",
                        "Not Required (Preventive control succeeded)",
                        "usr_secadmin_demo",
                    ),
                )

            # 4. Seed one synthetic parental consent record (strictly synthetic minor reference)
            pc_count = conn.execute("SELECT COUNT(*) FROM parental_consents").fetchone()[0]
            if pc_count == 0:
                conn.execute(
                    """
                    INSERT INTO parental_consents (
                        record_id, synthetic_minor_ref, guardian_user_id, age_band,
                        verification_method, purpose_scope, notice_version, status,
                        safeguards_json, created_at, verified_at, is_simulated
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        "VPC-SIM-2026-001",
                        "SYNTHETIC-PROSPECTIVE-APPLICANT-U18-001 (No Real Child Data)",
                        "usr_guardian_demo",
                        "16-17 (Prospective B.E. Applicant — Synthetic)",
                        "Simulated DigiLocker / Guardian Identity Token Verification",
                        "Admissions FAQ & Eligibility Guidance Only (Zero profiling, zero tracking, zero ads)",
                        "1.0.0",
                        "verified",
                        json.dumps([
                            "No behavioral monitoring or tracking",
                            "No targeted advertising",
                            "Strict institutional Q&A scope only",
                            "No real minor personal data collected in academic demo",
                        ]),
                        now,
                        now,
                    ),
                )

            # 5. Record genesis audit entry on initial creation
            audit_count = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
            if audit_count == 0 or seeded_any:
                append_audit_log(
                    conn,
                    actor_id="system",
                    actor_role="system",
                    action="governance_db_initialized",
                    target_record_ref="dpdp_governance.db",
                    result="success",
                    details_sanitized="Initialized DPDP Governance schema, immutability triggers, notice v1.0.0, and synthetic demo records.",
                )

            conn.commit()
            _INITIALIZED_PATHS.add(key)
        finally:
            conn.close()
        return path
