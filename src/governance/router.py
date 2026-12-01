"""
FastAPI Router for the DPDP Privacy & Governance Centre.

Mounted under /governance on the existing FastAPI application.
Enforces Pydantic input validation, Bearer token authentication,
Role-Based Access Control (RBAC), and immutable audit logging.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.governance import auth as gov_auth
from src.governance import service as gov_service

router = APIRouter(prefix="/governance", tags=["DPDP Privacy & Governance"])


# ==============================================================================
# Request Schemas (Strict Input Validation)
# ==============================================================================

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class DemoLoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)


class ConsentGrantRequest(BaseModel):
    purpose_code: str = Field(..., min_length=2, max_length=80)
    notice_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    notice_acknowledged: bool = Field(..., description="Confirms Privacy Notice was displayed and acknowledged.")
    affirmative_consent: bool = Field(..., description="Clear affirmative action by the Data Principal.")


class ConsentWithdrawRequest(BaseModel):
    consent_id: str = Field(..., min_length=4, max_length=64)
    reason: Optional[str] = Field(default=None, max_length=300)


class AccessRightRequest(BaseModel):
    details: Optional[str] = Field(default=None, max_length=300)


class CorrectionRightRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=120)
    department: Optional[str] = Field(default=None, max_length=120)
    semester: Optional[str] = Field(default=None, max_length=60)
    preferred_contact: Optional[str] = Field(default=None, max_length=150)
    reason: Optional[str] = Field(default=None, max_length=300)


class ErasureRightRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=300)
    confirm_scoped_erasure: bool = Field(default=True)


class ResolveRightsRequest(BaseModel):
    status: str = Field(..., description="in_review | completed | rejected")
    resolution_notes: str = Field(..., min_length=3, max_length=500)


class GrievanceSubmitRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    subject: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=5, max_length=1000)


class ResolveGrievanceRequest(BaseModel):
    status: str = Field(..., description="under_review | resolved")
    resolution_notes: str = Field(..., min_length=3, max_length=500)


class ParentalConsentRequest(BaseModel):
    synthetic_minor_ref: str = Field(..., min_length=3, max_length=80)
    age_band: str = Field(default="16-17 (Synthetic Prospective Applicant)", min_length=2, max_length=80)
    verification_method: str = Field(
        default="Simulated DigiLocker / Guardian Identity Token", min_length=3, max_length=120
    )
    purpose_scope: str = Field(
        default="Admissions FAQ & Eligibility Guidance Only", min_length=5, max_length=200
    )
    confirm_synthetic_only: bool = Field(
        ..., description="Must confirm zero real child personal data is collected."
    )


class IncidentCreateRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=100)
    title: str = Field(..., min_length=5, max_length=200)
    severity: str = Field(..., description="low | medium | high | critical")
    response_actions: str = Field(..., min_length=5, max_length=500)
    board_notification_status: str = Field(default="Simulated Assessment Pending", max_length=200)
    principal_notification_status: str = Field(default="Simulated Assessment Pending", max_length=200)


class IncidentUpdateRequest(BaseModel):
    investigation_status: str = Field(..., description="detected | investigating | contained | resolved")
    response_actions: Optional[str] = Field(default=None, max_length=500)
    board_notification_status: Optional[str] = Field(default=None, max_length=200)
    principal_notification_status: Optional[str] = Field(default=None, max_length=200)


# ==============================================================================
# Authentication & Demo Identity Endpoints
# ==============================================================================

@router.get("/auth/demo-accounts")
def list_demo_accounts():
    """Lists non-secret synthetic academic demo accounts for governance walkthrough."""
    return {"accounts": gov_auth.list_demo_accounts_public()}


@router.post("/auth/login")
def login(req: LoginRequest):
    """Authenticates a user with username/password and issues a Bearer token."""
    return gov_auth.authenticate_user(req.username, req.password)


@router.post("/auth/demo-login")
def demo_login(req: DemoLoginRequest):
    """Quick login for explicitly seeded synthetic demo roles."""
    return gov_auth.authenticate_demo_role(req.username)


@router.get("/auth/me")
def get_me(user: dict = Depends(gov_auth.get_current_user)):
    """Returns currently authenticated governance identity and synthetic profile."""
    profile = gov_service.get_principal_profile(user)
    safe_user = {k: v for k, v in user.items() if not k.startswith("_")}
    return {"user": safe_user, "profile": profile}


@router.post("/auth/logout")
def logout(user: dict = Depends(gov_auth.get_current_user)):
    """Revokes current Bearer session."""
    gov_auth.revoke_session(user["_raw_token"], user)
    return {"message": "Signed out of DPDP Governance Centre."}


# ==============================================================================
# Overview & Public Transparency Endpoints (Sections A, C, F, Status)
# ==============================================================================

@router.get("/status")
def governance_status():
    """Aggregate real-time governance overview metrics (no PII)."""
    return gov_service.get_governance_status()


@router.get("/privacy-notice")
def privacy_notice():
    """DPDP Section 5 Privacy Notice (publicly accessible prior to consent)."""
    return gov_service.get_privacy_notice()


@router.get("/data-inventory")
def data_inventory():
    """Actual RVCE Campus Assistant data inventory, storage, classification, and retention."""
    return gov_service.get_data_inventory()


@router.get("/security")
def security_posture():
    """Actual implemented security & privacy controls (zero credentials/secrets exposed)."""
    return gov_service.get_security_posture()


@router.get("/children-protection")
def children_protection():
    """DPDP Section 9 under-18 safeguards and synthetic verifiable parental consent workflow."""
    return gov_service.get_children_protection_info()


# ==============================================================================
# Authenticated Consent Management Endpoints (Section B)
# ==============================================================================

@router.post("/consent")
def grant_consent(
    req: ConsentGrantRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.record_consent(
        user=user,
        purpose_code=req.purpose_code,
        notice_version=req.notice_version,
        notice_acknowledged=req.notice_acknowledged,
        affirmative_consent=req.affirmative_consent,
    )


@router.get("/consent/history")
def consent_history(user: dict = Depends(gov_auth.get_current_user)):
    return gov_service.get_consent_history(user)


@router.post("/consent/withdraw")
def withdraw_consent(
    req: ConsentWithdrawRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.withdraw_consent(user=user, consent_id=req.consent_id, reason=req.reason)


# ==============================================================================
# Authenticated Data Principal Rights Endpoints (Section D & G)
# ==============================================================================

@router.post("/rights/access")
def request_access(
    req: AccessRightRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.submit_access_request(user=user, details=req.details)


@router.post("/rights/correction")
def request_correction(
    req: CorrectionRightRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.submit_correction_request(
        user=user,
        display_name=req.display_name,
        department=req.department,
        semester=req.semester,
        preferred_contact=req.preferred_contact,
        reason=req.reason,
    )


@router.post("/rights/erasure")
def request_erasure(
    req: ErasureRightRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.submit_erasure_request(
        user=user,
        reason=req.reason,
        confirm_scoped_erasure=req.confirm_scoped_erasure,
    )


@router.get("/rights/requests")
def get_rights_requests(user: dict = Depends(gov_auth.get_current_user)):
    return gov_service.list_rights_requests(user)


@router.post("/rights/{request_id}/resolve")
def resolve_rights(
    request_id: str,
    req: ResolveRightsRequest,
    officer: dict = Depends(gov_auth.require_roles("dpo", "security_admin")),
):
    return gov_service.resolve_rights_request(
        officer=officer,
        request_id=request_id,
        new_status=req.status,
        resolution_notes=req.resolution_notes,
    )


@router.get("/retention")
def retention_overview(user: dict = Depends(gov_auth.get_current_user)):
    return gov_service.get_retention_overview(user)


# ==============================================================================
# Children's Data Verifiable Parental Consent (Section E)
# ==============================================================================

@router.post("/children-protection/parental-consent")
def record_parental_consent(
    req: ParentalConsentRequest,
    user: dict = Depends(gov_auth.require_roles("parent_guardian", "dpo")),
):
    return gov_service.submit_parental_consent(
        user=user,
        synthetic_minor_ref=req.synthetic_minor_ref,
        age_band=req.age_band,
        verification_method=req.verification_method,
        purpose_scope=req.purpose_scope,
        confirm_synthetic_only=req.confirm_synthetic_only,
    )


# ==============================================================================
# Breach & Incident Management (Section H — Strictly Synthetic Drills)
# ==============================================================================

@router.get("/incidents")
def list_incidents(user: dict = Depends(gov_auth.get_current_user)):
    return gov_service.list_security_incidents()


@router.post("/incidents")
def create_incident(
    req: IncidentCreateRequest,
    admin: dict = Depends(gov_auth.require_roles("security_admin", "dpo")),
):
    return gov_service.create_simulated_incident(
        admin=admin,
        category=req.category,
        title=req.title,
        severity=req.severity,
        response_actions=req.response_actions,
        board_notification_status=req.board_notification_status,
        principal_notification_status=req.principal_notification_status,
    )


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: str,
    req: IncidentUpdateRequest,
    admin: dict = Depends(gov_auth.require_roles("security_admin", "dpo")),
):
    return gov_service.update_incident_status(
        admin=admin,
        incident_id=incident_id,
        investigation_status=req.investigation_status,
        response_actions=req.response_actions,
        board_notification_status=req.board_notification_status,
        principal_notification_status=req.principal_notification_status,
    )


# ==============================================================================
# Grievance Redressal (Section I)
# ==============================================================================

@router.post("/grievances")
def submit_grievance(
    req: GrievanceSubmitRequest,
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.submit_grievance(
        user=user,
        category=req.category,
        subject=req.subject,
        description=req.description,
    )


@router.get("/grievances")
def get_grievances(user: dict = Depends(gov_auth.get_current_user)):
    return gov_service.list_grievances(user)


@router.post("/grievances/{grievance_ref}/resolve")
def resolve_grievance(
    grievance_ref: str,
    req: ResolveGrievanceRequest,
    officer: dict = Depends(gov_auth.require_roles("dpo", "security_admin")),
):
    return gov_service.resolve_grievance(
        officer=officer,
        grievance_ref=grievance_ref,
        new_status=req.status,
        resolution_notes=req.resolution_notes,
    )


# ==============================================================================
# Audit & Accountability (Section J)
# ==============================================================================

@router.get("/audit")
def get_audit_trail(
    limit: int = Query(default=100, ge=1, le=500),
    user: dict = Depends(gov_auth.get_current_user),
):
    return gov_service.list_audit_logs(user=user, limit=limit)
