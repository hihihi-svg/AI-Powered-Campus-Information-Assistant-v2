"""Metadata normalization functions for dates, academic years, placement years, departments, companies, and categories."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from dateutil import parser as dt_parser

# Canonical Department Mappings
DEPT_MAP = {
    "cs": "Computer Science and Engineering",
    "cse": "Computer Science and Engineering",
    "computer science": "Computer Science and Engineering",
    "computer science and engineering": "Computer Science and Engineering",
    "ise": "Information Science and Engineering",
    "is": "Information Science and Engineering",
    "information science": "Information Science and Engineering",
    "information science and engineering": "Information Science and Engineering",
    "aiml": "Artificial Intelligence and Machine Learning",
    "ai/ml": "Artificial Intelligence and Machine Learning",
    "ai & ml": "Artificial Intelligence and Machine Learning",
    "ai and ml": "Artificial Intelligence and Machine Learning",
    "artificial intelligence": "Artificial Intelligence and Machine Learning",
    "artificial intelligence and machine learning": "Artificial Intelligence and Machine Learning",
    "cd": "Computer Science and Design",
    "csd": "Computer Science and Design",
    "computer science and design": "Computer Science and Design",
    "cy": "Computer Science and Engineering (Cyber Security)",
    "cys": "Computer Science and Engineering (Cyber Security)",
    "cyber": "Computer Science and Engineering (Cyber Security)",
    "cyber security": "Computer Science and Engineering (Cyber Security)",
    "ece": "Electronics and Communication Engineering",
    "ec": "Electronics and Communication Engineering",
    "electronics and communication": "Electronics and Communication Engineering",
    "electronics and communication engineering": "Electronics and Communication Engineering",
    "eee": "Electrical and Electronics Engineering",
    "ee": "Electrical and Electronics Engineering",
    "electrical and electronics": "Electrical and Electronics Engineering",
    "ete": "Electronics and Telecommunication Engineering",
    "eie": "Electronics and Instrumentation Engineering",
    "it": "Instrumentation Technology",
    "me": "Mechanical Engineering",
    "mech": "Mechanical Engineering",
    "mechanical": "Mechanical Engineering",
    "mechanical engineering": "Mechanical Engineering",
    "cv": "Civil Engineering",
    "civil": "Civil Engineering",
    "civil engineering": "Civil Engineering",
    "ch": "Chemical Engineering",
    "chem": "Chemical Engineering",
    "chemical": "Chemical Engineering",
    "chemical engineering": "Chemical Engineering",
    "bt": "Biotechnology",
    "biotechnology": "Biotechnology",
    "as": "Aerospace Engineering",
    "ase": "Aerospace Engineering",
    "aerospace": "Aerospace Engineering",
    "iem": "Industrial Engineering and Management",
    "mca": "Master of Computer Applications",
    "m.tech": "Master of Technology",
    "mba": "Master of Business Administration"
}

def normalize_department(dept_raw: str | None) -> str | None:
    if not dept_raw:
        return None
    d = dept_raw.strip().lower()
    # Direct lookup
    if d in DEPT_MAP:
        return DEPT_MAP[d]
    # Check normalized sub-strings
    for k, v in DEPT_MAP.items():
        if re.search(rf"\b{re.escape(k)}\b", d):
            return v
    return dept_raw.strip()

def normalize_date(date_raw: str | None) -> str | None:
    """Parse raw dates into ISO 8601 UTC string (YYYY-MM-DDTHH:MM:SSZ). Never fabricates dates."""
    if not date_raw:
        return None
    try:
        dt = dt_parser.parse(str(date_raw))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.isoformat(timespec="seconds")
    except Exception:
        # Check for DD-MM-YYYY or DD.MM.YYYY
        m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", str(date_raw))
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if y < 100:
                y += 2000
            try:
                dt = datetime(y, mo, d, tzinfo=timezone.utc)
                return dt.isoformat(timespec="seconds")
            except Exception:
                pass
        return None

def normalize_academic_year(raw: str | None) -> str | None:
    """Normalizes academic year strings like '2026-27', '2026-2027', '26-27' to '2026-2027'."""
    if not raw:
        return None
    s = str(raw).strip()
    m = re.search(r"(20\d\d)\s*[-/]\s*(\d{2,4})", s)
    if m:
        y1 = int(m.group(1))
        y2 = int(m.group(2))
        if y2 < 100:
            y2 = (y1 // 100) * 100 + y2
        return f"{y1}-{y2}"
    m_single = re.search(r"\b(20\d\d)\b", s)
    if m_single:
        y = int(m_single.group(1))
        return f"{y}-{y+1}"
    return s

def normalize_placement_year(raw: int | str | None) -> int | None:
    if not raw:
        return None
    try:
        y = int(str(raw).strip())
        if 2000 <= y <= 2100:
            return y
    except ValueError:
        m = re.search(r"\b(20\d\d)\b", str(raw))
        if m:
            return int(m.group(1))
    return None

def normalize_company_name(raw_name: str | None) -> str | None:
    if not raw_name:
        return None
    name = raw_name.strip()
    # Normalize common casing and noise
    # Keep original characters but clean spaces
    name = re.sub(r"\s+", " ", name)
    # Standardize known variations if any
    replacements = {
        "cisco systems": "Cisco",
        "cisco": "Cisco",
        "phonepe": "PhonePe",
        "microsoft": "Microsoft",
        "google": "Google",
        "amazon": "Amazon",
        "deloitte": "Deloitte",
        "goldman sachs": "Goldman Sachs",
        "morgan stanley": "Morgan Stanley",
        "jp morgan": "J.P. Morgan",
        "jpmorgan": "J.P. Morgan",
        "j.p. morgan": "J.P. Morgan",
        "walmart": "Walmart",
        "walmart global tech": "Walmart Global Tech",
        "sap labs": "SAP Labs",
        "oracle": "Oracle",
        "texas instruments": "Texas Instruments",
        "qualcomm": "Qualcomm",
        "mercedes-benz": "Mercedes-Benz",
        "mercedes benz": "Mercedes-Benz",
        "samsung": "Samsung",
        "samsung r&d": "Samsung R&D"
    }
    low = name.lower()
    return replacements.get(low, name)
