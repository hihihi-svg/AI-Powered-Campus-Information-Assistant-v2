"""DPDP Privacy & Governance backend module for RVCE Campus Information Assistant."""

from src.governance.router import router as governance_router
from src.governance.database import init_governance_db, get_governance_db_path

__all__ = ["governance_router", "init_governance_db", "get_governance_db_path"]
