"""Conflict detection across and within sources:
- Compares facts across sources (e.g. minimum CGPA, CTC / packages, fee payment deadlines, admission criteria)
- Flags discrepancies without overwriting any original records.
"""
from __future__ import annotations

import re
from collections import defaultdict
from src.normalization.metadata import normalize_company_name

class ConflictDetector:
    def __init__(self):
        # Company CGPA and package by company
        self.company_records = defaultdict(list)
        # Fee circular dates and amounts
        self.fee_deadlines = defaultdict(list)
        # Placement offers: packages by company and branch
        self.offer_packages = defaultdict(list)
        self.conflicts = []

    def register_lmpp_company(self, doc_id: str, company_name: str, min_cgpa: float | None, ctc_rupees: int | float | None, roles: list, visit_year: int | None):
        norm_name = normalize_company_name(company_name)
        if not norm_name:
            return
        self.company_records[norm_name.lower()].append({
            "doc_id": doc_id,
            "source": "lmpp",
            "company_name": company_name,
            "min_cgpa": min_cgpa,
            "ctc_rupees": ctc_rupees,
            "roles": roles,
            "visit_year": visit_year
        })

    def register_placement_offer(self, doc_id: str, company_name: str, branch: str, ctc_lpa: float | None, offer_type: str | None, batch: int | None):
        norm_name = normalize_company_name(company_name)
        if not norm_name:
            return
        self.offer_packages[norm_name.lower()].append({
            "doc_id": doc_id,
            "source": "placement_offers",
            "company_name": company_name,
            "branch": branch,
            "ctc_lpa": ctc_lpa,
            "offer_type": offer_type,
            "batch": batch
        })

    def register_pdf_circular(self, doc_id: str, title: str, content: str, academic_year: str | None):
        # Detect fee deadlines, extension notices, etc.
        m_dates = re.findall(r"\b(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})\b", content)
        m_fees = re.findall(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{2})?)", content)
        if "fee" in title.lower() or "circular" in title.lower():
            self.fee_deadlines[title].append({
                "doc_id": doc_id,
                "academic_year": academic_year,
                "dates_mentioned": m_dates[:5],
                "fees_mentioned": m_fees[:5]
            })

    def detect_conflicts(self) -> list[dict]:
        conflicts = []

        # 1. Company CGPA variations within LMPP or across years
        for comp, recs in self.company_records.items():
            cgpas = {r["min_cgpa"] for r in recs if r["min_cgpa"] is not None}
            if len(cgpas) > 1:
                conflicts.append({
                    "conflict_type": "company_eligibility_cgpa_variance",
                    "entity": comp,
                    "description": f"Multiple minimum CGPA criteria reported for {comp}: {sorted(list(cgpas))}",
                    "records": [{"doc_id": r["doc_id"], "year": r["visit_year"], "min_cgpa": r["min_cgpa"]} for r in recs]
                })

        # 2. Package cross-check: LMPP stated CTC vs Placement Offer recorded CTC
        for comp, lmpp_recs in self.company_records.items():
            if comp in self.offer_packages:
                offer_recs = self.offer_packages[comp]
                offer_ctcs = {round(r["ctc_lpa"], 2) for r in offer_recs if r["ctc_lpa"] is not None}
                
                # Check lmpp stated totalCtcRupees (e.g. 3275000 -> 32.75 LPA)
                for lr in lmpp_recs:
                    if lr["ctc_rupees"]:
                        lpa = round(lr["ctc_rupees"] / 100000.0, 2)
                        # If offers exist for batch ~2027 and differ significantly
                        if offer_ctcs and not any(abs(lpa - octc) < 0.5 for octc in offer_ctcs):
                            conflicts.append({
                                "conflict_type": "company_ctc_discrepancy_across_sources",
                                "entity": comp,
                                "description": f"LMPP lists CTC as {lpa} LPA, but 2027 placement offers show {sorted(list(offer_ctcs))} LPA",
                                "lmpp_doc_id": lr["doc_id"],
                                "lmpp_ctc_lpa": lpa,
                                "offer_doc_sample": offer_recs[0]["doc_id"],
                                "offer_ctcs_lpa": sorted(list(offer_ctcs))
                            })
                            break

        # 3. PDF fee extension circulars vs original fee circulars
        # Detect if an extension circular exists for the same semester/year
        circular_titles = list(self.fee_deadlines.keys())
        for i in range(len(circular_titles)):
            for j in range(i + 1, len(circular_titles)):
                t1, t2 = circular_titles[i], circular_titles[j]
                if ("extension" in t1.lower() and not "extension" in t2.lower()) or ("extension" in t2.lower() and not "extension" in t1.lower()):
                    # Check if they share keywords (e.g., higher semester, pg, ug)
                    w1 = set(re.findall(r"\w+", t1.lower()))
                    w2 = set(re.findall(r"\w+", t2.lower()))
                    common = w1 & w2 & {"ug", "pg", "higher", "semester", "fee", "admission"}
                    if len(common) >= 3:
                        conflicts.append({
                            "conflict_type": "fee_circular_extension_supersession",
                            "entity": f"{t1} vs {t2}",
                            "description": "Fee payment circular has a corresponding extension circular with updated dates/deadlines",
                            "circular_1": {"title": t1, "records": self.fee_deadlines[t1]},
                            "circular_2": {"title": t2, "records": self.fee_deadlines[t2]}
                        })

        self.conflicts = conflicts
        return conflicts
