"""
Authentication & Role-Based Access Control (RBAC) for DPDP Governance Centre.

Provides:
  - Password login with PBKDF2-HMAC-SHA256 verification.
  - Cryptographically random Bearer tokens stored as SHA-256 hashes in SQLite.
  - FastAPI dependencies: get_current_user, optional_current_user, require_roles.
  - Automatic audit logging of unauthorized/forbidden access attempts.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.governance.database import (
    DEMO_ACCOUNTS_SPEC,
    append_audit_log,
    get_connection,
    init_governance_db,
    utc_now_iso,
    verify_password,
)

_bearer_scheme = HTTPBearer(auto_error=False)
SESSION_TTL_HOURS = 12


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def list_demo_accounts_public() -> list[dict[str, Any]]:
    """Returns non-secret metadata for academic demo login switcher."""
    return [
        {
            "username": acc["username"],
            "display_name": acc["display_name"],
            "role": acc["role"],
            "department": acc["department"],
            "is_demo": True,
        }
        for acc in DEMO_ACCOUNTS_SPEC
    ]


def authenticate_user(username: str, password: str) -> dict[str, Any]:
    """Authenticates a governance user and creates a persistent Bearer session."""
    init_governance_db()
    conn = get_connection()
    try:
        user = conn.execute(
            "SELECT * FROM governance_users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if not user or not verify_password(password, user["password_hash"]):
            append_audit_log(
                conn,
                actor_id=f"unauthenticated:{username.strip()[:32]}",
                actor_role="anonymous",
                action="auth_login_failed",
                target_record_ref="governance_sessions",
                result="denied",
                details_sanitized="Invalid credentials submitted to /governance/auth/login",
            )
            conn.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )

        raw_token = f"dpdp_{secrets.token_urlsafe(32)}"
        token_hash = _hash_token(raw_token)
        now_dt = datetime.now(timezone.utc)
        expires_at = (now_dt + timedelta(hours=SESSION_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")

        conn.execute(
            """
            INSERT INTO governance_sessions (token_hash, user_id, role, created_at, expires_at, revoked)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (token_hash, user["user_id"], user["role"], utc_now_iso(), expires_at),
        )
        append_audit_log(
            conn,
            actor_id=user["user_id"],
            actor_role=user["role"],
            action="auth_login_success",
            target_record_ref=f"user:{user['user_id']}",
            result="success",
            details_sanitized=f"Issued Bearer session expiring at {expires_at}",
        )
        conn.commit()
        return {
            "access_token": raw_token,
            "token_type": "bearer",
            "expires_at": expires_at,
            "user": {
                "user_id": user["user_id"],
                "username": user["username"],
                "display_name": user["display_name"],
                "email": user["email"],
                "role": user["role"],
                "age_group": user["age_group"],
                "is_demo": bool(user["is_demo"]),
            },
        }
    finally:
        conn.close()


def authenticate_demo_role(username: str) -> dict[str, Any]:
    """Issues a session for one of the explicitly seeded academic demo accounts."""
    spec = next((a for a in DEMO_ACCOUNTS_SPEC if a["username"] == username), None)
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo account not found.",
        )
    return authenticate_user(spec["username"], spec["password"])


def revoke_session(raw_token: str, user: dict[str, Any]) -> None:
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE governance_sessions SET revoked = 1 WHERE token_hash = ?",
            (_hash_token(raw_token),),
        )
        append_audit_log(
            conn,
            actor_id=user["user_id"],
            actor_role=user["role"],
            action="auth_logout",
            target_record_ref=f"user:{user['user_id']}",
            result="success",
            details_sanitized="Session token revoked by user.",
        )
        conn.commit()
    finally:
        conn.close()


def _resolve_token_user(raw_token: str) -> Optional[dict[str, Any]]:
    init_governance_db()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT s.expires_at, s.revoked, u.user_id, u.username, u.display_name,
                   u.email, u.role, u.age_group, u.is_demo
            FROM governance_sessions s
            JOIN governance_users u ON u.user_id = s.user_id
            WHERE s.token_hash = ?
            """,
            (_hash_token(raw_token),),
        ).fetchone()
        if not row or row["revoked"]:
            return None
        if row["expires_at"] < utc_now_iso():
            return None
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "email": row["email"],
            "role": row["role"],
            "age_group": row["age_group"],
            "is_demo": bool(row["is_demo"]),
            "_raw_token": raw_token,
        }
    finally:
        conn.close()


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """Enforces Bearer authentication and logs unauthorized access attempts."""
    if not credentials or not credentials.credentials:
        _log_denied(request, actor_id="anonymous", actor_role="anonymous", reason="Missing Bearer token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in to the DPDP Governance Centre to access this resource.",
        )
    user = _resolve_token_user(credentials.credentials)
    if not user:
        _log_denied(request, actor_id="invalid_token", actor_role="anonymous", reason="Invalid or expired Bearer token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired. Please sign in again.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    """Dependency factory enforcing Role-Based Access Control (RBAC)."""

    def _checker(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            _log_denied(
                request,
                actor_id=user["user_id"],
                actor_role=user["role"],
                reason=f"Role '{user['role']}' not in allowed roles {list(allowed_roles)}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: requires one of roles {list(allowed_roles)}.",
            )
        return user

    return _checker


def _log_denied(request: Request, actor_id: str, actor_role: str, reason: str) -> None:
    try:
        init_governance_db()
        conn = get_connection()
        try:
            append_audit_log(
                conn,
                actor_id=actor_id,
                actor_role=actor_role,
                action="unauthorized_access_denied",
                target_record_ref=f"{request.method} {request.url.path}",
                result="denied",
                details_sanitized=reason,
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass
