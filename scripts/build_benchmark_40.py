"""Build and verify the unified 40-question RVCE RAG benchmark & drift datasets.

Generates:
  - data/benchmark/benchmark_40.csv
  - data/benchmark/benchmark_40.json
  - data/drift/baseline_queries.csv
  - data/drift/normal_replay_queries.csv
  - data/drift/shifted_queries.csv

Every single benchmark question is programmatically verified against
data/chunks/campus_chunks.jsonl to guarantee that all source_chunk_ids exist
and every source_excerpt is verbatim from the indexed campus corpus.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

DATASET_VERSION = "1.0.0"
CHUNKS_PATH = Path("data/chunks/campus_chunks.jsonl")
BENCHMARK_DIR = Path("data/benchmark")
DRIFT_DIR = Path("data/drift")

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


def load_chunk_index(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Chunk corpus not found at {path}")
    index: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            cid = rec.get("chunk_id")
            if cid:
                index[cid] = rec
    return index


def get_chunk_text(rec: dict[str, Any]) -> str:
    return (rec.get("text") or rec.get("content") or "").strip()


def normalize_ws(text: str) -> str:
    return " ".join(text.split())


def extract_verified_excerpt(
    chunk_index: dict[str, dict[str, Any]],
    chunk_ids: list[str],
    anchor_phrase: str,
    max_len: int = 280,
) -> str:
    """Verify every chunk_id exists and pull a clean verbatim excerpt containing anchor_phrase."""
    for cid in chunk_ids:
        if cid not in chunk_index:
            raise ValueError(f"Chunk ID not found in campus_chunks.jsonl: {cid}")

    primary_text = normalize_ws(get_chunk_text(chunk_index[chunk_ids[0]]))
    needle = normalize_ws(anchor_phrase)
    pos = primary_text.lower().find(needle.lower())
    if pos == -1:
        # Try across remaining chunks in chunk_ids
        for cid in chunk_ids[1:]:
            alt_text = normalize_ws(get_chunk_text(chunk_index[cid]))
            alt_pos = alt_text.lower().find(needle.lower())
            if alt_pos != -1:
                primary_text = alt_text
                pos = alt_pos
                break
    if pos == -1:
        raise ValueError(
            f"Anchor phrase {anchor_phrase!r} not found verbatim in chunks {chunk_ids}"
        )

    start = max(0, pos - 40)
    end = min(len(primary_text), pos + len(needle) + (max_len - len(needle) - 40))
    if end - start < max_len and start > 0:
        start = max(0, end - max_len)
    excerpt = primary_text[start:end].strip()
    return excerpt


# ==============================================================================
# 40 Verified Benchmark Questions (5 x 8 Categories)
# ==============================================================================

BENCHMARK_SPECS: list[dict[str, Any]] = [
    # --------------------------------------------------------------------------
    # Category 1: campus_general (Q001 - Q005)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q001",
        "category": "campus_general",
        "question": "Who is the Principal and who is the Vice-Principal of RV College of Engineering, and what are their official email addresses?",
        "reference_answer": "Dr. K.N. Subramanya is the Principal (principal@rvce.edu.in) and Dr. K.S Geetha is the Vice-Principal (viceprincipal@rvce.edu.in) of RV College of Engineering.",
        "expected_keywords": ["Dr. K.N. Subramanya", "principal@rvce.edu.in", "Dr. K.S Geetha", "viceprincipal@rvce.edu.in"],
        "source_document": "Key Executives - RVCE Main (https://rvce.edu.in/about_us/key-executives/)",
        "source_chunk_ids": ["chk_doc_rvcesite_85c846dcd704_001"],
        "anchor": "Dr. K.N. Subramanya Principal principal@rvce.edu.in",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q002",
        "category": "campus_general",
        "question": "What is the official postal address and contact phone number of RV College of Engineering?",
        "reference_answer": "The official address is RV College of Engineering, RV Vidyanikethan Post, Mysuru Road, Bengaluru - 560 059. Contact phone numbers are +91-080-68188112 / 8111 (Fax: 91-080-6717 8011).",
        "expected_keywords": ["RV Vidyanikethan Post", "Mysuru Road", "560 059", "68188112", "8111"],
        "source_document": "Contact RV College of Engineering (https://rvce.edu.in/contact-us/)",
        "source_chunk_ids": ["chk_doc_rvcesite_02f77c92d894_001"],
        "anchor": "RV Vidyanikethan Post, Mysuru Road, Bengaluru",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q003",
        "category": "campus_general",
        "question": "What are the regular college timings and Saturday working schedule at RV College of Engineering?",
        "reference_answer": "College timings are Monday to Friday from 9.00 AM to 5.00 PM, and Saturday from 9.00 AM to 1.45 PM, with classes held on the 2nd, 4th, and 5th Saturdays while 1st and 3rd Saturdays are holidays.",
        "expected_keywords": ["9.00 AM", "5.00 PM", "1.45 PM", "2nd, 4th and 5th Saturdays", "1st and 3rd Saturdays"],
        "source_document": "FAQ - RVCE Main (https://rvce.edu.in/about_us/faq/)",
        "source_chunk_ids": ["chk_doc_rvcesite_c521ba37e2ea_001"],
        "anchor": "Monday to Friday: 9.00 AM to 5.00 PM",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q004",
        "category": "campus_general",
        "question": "How can someone reach RV College of Engineering by BMTC bus or Metro, and how far is the campus from Kengeri Railway Station?",
        "reference_answer": "Take any BMTC bus travelling towards Kengeri or Bidadi and alight at the RVCE stop, or take Metro trains towards Kengeri and alight at the Pattanagere stop. The campus is nearly 4 kms from Kengeri Railway Station and nearly 13 kms from Bangalore Railway Station / Kempegowda Bus Stand / K R Market.",
        "expected_keywords": ["BMTC", "RVCE stop", "Pattanagere", "4Kms", "Kengeri"],
        "source_document": "2-KEA-QUOTA-ADMISSION-PROCESS-FEES-DETAILS-FOR-1ST-YEAR-B.E-2026-27-1.pdf (Page 2)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_45b8e54ffcbe_0002_001"],
        "anchor": "Alight atPattanagere stop",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q005",
        "category": "campus_general",
        "question": "What research and consulting metrics does RVCE highlight over the last five years, including faculty PhD percentage, publications, patents, and Centres of Excellence?",
        "reference_answer": "More than 75% of RVCE faculty hold PhDs. Over the last five years, RVCE executed over 100 government-sponsored research projects worth Rs. 10 crores, over 400 industry consultancy assignments generating Rs. 16 crores, more than 4,500 publications indexed in Scopus and Web of Science, over 100 patents filed (46 granted), 20 Centres of Excellence, 8 Centres of Competence, and over 100 MoUs.",
        "expected_keywords": ["75%", "100", "10 crores", "16 crores", "4500", "46 granted", "20 Centres of Excellence"],
        "source_document": "Research & Consulting - RVCE Main (https://rvce.edu.in/research_consulting/)",
        "source_chunk_ids": ["chk_doc_rvcesite_256917a754d4_001"],
        "anchor": "more than 75% of the faculty holding PhDs",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    # --------------------------------------------------------------------------
    # Category 2: academic_departments (Q006 - Q010)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q006",
        "category": "academic_departments",
        "question": "When was the Department of Computer Science and Engineering established at RVCE, and what B.E. specialisations does it offer?",
        "reference_answer": "Established in 1984, the Department of Computer Science and Engineering offers B.E. in Computer Science (since 1984), along with specialisations in Data Science and Cyber Security (from 2022-23) and Artificial Intelligence and Machine Learning (from 2024-25).",
        "expected_keywords": ["1984", "Data Science", "Cyber Security", "2022-23", "Artificial Intelligence and Machine Learning", "2024-25"],
        "source_document": "About the Department - Computer Science and Engineering (https://rvce.edu.in/department/cse/about_the_department/)",
        "source_chunk_ids": ["chk_doc_rvcesite_462415ab256b_001"],
        "anchor": "Established in 1984, the Department of Computer Science and Engineering",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q007",
        "category": "academic_departments",
        "question": "When was the Department of Artificial Intelligence and Machine Learning established at RVCE, how did its intake increase, and what was it rebranded to in 2024?",
        "reference_answer": "The Department of Artificial Intelligence & Machine Learning was established in 2021 with an initial intake of 60 students, which increased to 120 in 2023. From the academic year 2024, it was rebranded as Computer Science Engineering (Artificial Intelligence and Machine Learning).",
        "expected_keywords": ["2021", "60", "120", "2023", "2024", "Computer Science Engineering (Artificial Intelligence and Machine Learning)"],
        "source_document": "AI & ML Dept - RVCE Bengaluru (https://rvce.edu.in/department/ai_ml/about_the_department/)",
        "source_chunk_ids": ["chk_doc_rvcesite_9c7eda3672a9_001"],
        "anchor": "established in 2021 with an initial intake of 60 students, which increased to 120 in 2023",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q008",
        "category": "academic_departments",
        "question": "What degree programmes, intake capacities, and average placement package are offered by RVCE's Information Science and Engineering Department?",
        "reference_answer": "The Department of Information Science and Engineering offers a B.E. programme (intake 135), M.Tech in Software Engineering and Information Technology (18 each), and research programmes (M.Sc. Engg., Ph.D., and Integrated Ph.D.), with placements averaging Rs. 18 LPA.",
        "expected_keywords": ["135", "Software Engineering", "Information Technology", "18", "18 LPA"],
        "source_document": "About dept - Information Science and Engineering (https://rvce.edu.in/department/ise/about_dept/)",
        "source_chunk_ids": ["chk_doc_rvcesite_43dba307f243_001"],
        "anchor": "B.E. programme (Intake: 135), M.Tech in Software Engineering and Information Technology (18 each)",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q009",
        "category": "academic_departments",
        "question": "When was the MCA Department at RVCE established, what is its sanctioned intake, and what is its NBA accreditation record?",
        "reference_answer": "Established in 1997 as RVCE's first postgraduate programme and affiliated with VTU Belagavi, the autonomous MCA programme (autonomous since 2016) has a sanctioned intake of 120 and holds four NBA accreditations (current validity 2021-2026).",
        "expected_keywords": ["1997", "120", "four NBA accreditations", "2021", "2026", "VTU"],
        "source_document": "About the Department of MCA | RVCE (https://rvce.edu.in/department/mca/about_the_department/)",
        "source_chunk_ids": ["chk_doc_rvcesite_f1d59a8e86bc_001"],
        "anchor": "Established in 1997, RV College of Engineering's MCA Department was its first postgraduate programme",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q010",
        "category": "academic_departments",
        "question": "When was the Electronics and Communication Engineering Department at RVCE established, and which undergraduate and postgraduate programmes does it offer?",
        "reference_answer": "Established in 1972 under Bangalore University and autonomous since 2007 (affiliated to VTU, Belagavi), the ECE Department offers a B.E. undergraduate programme, an M.Tech postgraduate programme in VLSI Design and Embedded Systems, and research programmes.",
        "expected_keywords": ["1972", "2007", "VTU", "VLSI Design and Embedded Systems", "M.Tech"],
        "source_document": "About department - Electronics and Communication Engineering (https://rvce.edu.in/department/ece/about_department/)",
        "source_chunk_ids": ["chk_doc_rvcesite_20cb71a4d4a0_001"],
        "anchor": "Electronics and Communication Engineering Department, established in 1972",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    # --------------------------------------------------------------------------
    # Category 3: admissions_eligibility (Q011 - Q015)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q011",
        "category": "admissions_eligibility",
        "question": "What are the academic eligibility criteria for General Merit and SC/ST/OBC Karnataka candidates applying to 4-year B.E. programmes at RVCE?",
        "reference_answer": "Candidates must have passed 2nd PUC / 12th Standard or equivalent with English as one of the languages. General Merit candidates need at least 45% aggregate marks in Physics and Mathematics (compulsory) plus Chemistry/Biotechnology/Biology/Computer Science/Electronics (optional), while SC/ST and OBC (Cat-I, 2A, 2B, 3A, 3B) candidates of Karnataka need at least 40% aggregate marks.",
        "expected_keywords": ["45%", "40%", "Physics", "Mathematics", "English", "2nd PUC"],
        "source_document": "Admissions - RVCE Main (https://rvce.edu.in/admissions/)",
        "source_chunk_ids": ["chk_doc_rvcesite_dc0a78db861d_001"],
        "anchor": "Minimum 45% aggregate marks in Physics and Mathematics (compulsory)",
        "difficulty": "easy",
        "answer_type": "eligibility",
    },
    {
        "question_id": "Q012",
        "category": "admissions_eligibility",
        "question": "Does RVCE conduct its own entrance examination or accept JEE Mains scores for B.E. admission, and what are the official admission modes?",
        "reference_answer": "No, RVCE does not conduct its own entrance examination and does not consider JEE Mains scores. Admission is granted through KEA counselling, COMEDK counselling for merit seats, or the Management Quota.",
        "expected_keywords": ["not conduct", "JEE Mains", "not considered", "KEA", "COMEDK", "Management Quota"],
        "source_document": "FAQ - RVCE Main (https://rvce.edu.in/about_us/faq/)",
        "source_chunk_ids": ["chk_doc_rvcesite_c521ba37e2ea_001"],
        "anchor": "RVCE does not conduct any entrance examination and does not consider JEE Mains scores",
        "difficulty": "easy",
        "answer_type": "eligibility",
    },
    {
        "question_id": "Q013",
        "category": "admissions_eligibility",
        "question": "What are the eligibility requirements and counselling pathway for Lateral Entry admission to 2nd year (3rd semester) B.E. programmes at RVCE?",
        "reference_answer": "Candidates who passed a Diploma or equivalent examination with at least 45% aggregate marks across all subjects in the final year (5th and 6th semesters) are eligible (minimum 40% for SC, ST, and Backward Class candidates of Karnataka). Admissions are done through KEA counselling under DCET.",
        "expected_keywords": ["Diploma", "45%", "40%", "5th and 6th semesters", "KEA", "DCET"],
        "source_document": "Admissions - RVCE Main (https://rvce.edu.in/admissions/)",
        "source_chunk_ids": ["chk_doc_rvcesite_dc0a78db861d_002"],
        "anchor": "passed a Diploma examination or equivalent examination with a minimum of 45% aggregate marks",
        "difficulty": "medium",
        "answer_type": "eligibility",
    },
    {
        "question_id": "Q014",
        "category": "admissions_eligibility",
        "question": "What are the Management Quota 10th, 11th, and 12th marks eligibility requirements and the total 4-year tuition fee for B.E. Computer Science & Engineering for 2026-27?",
        "reference_answer": "Management Quota candidates must secure at least 70% separately in Science and Mathematics in 10th Std, 65% separately in Maths and Physics in 11th Std, and 60% separately in Physics and Mathematics in 12th Std (if results are announced). For A.Y. 2026-27, B.E. Computer Science & Engineering tuition fees are Rs. 36 lakhs in 1st year and Rs. 13 lakhs per year in 2nd-4th years, totalling Rs. 75 lakhs (excluding approximately Rs. 65,000/year other fees).",
        "expected_keywords": ["70%", "65%", "60%", "36", "13", "75"],
        "source_document": "1ST-YEAR-BE-PROGRAM-MANAGEMENT-QUOTA-ADMISSION-2026-27.pdf (Page 1)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_896e0c954203_0001_001"],
        "anchor": "ComputerScience&Engineering 36 13 13 13 75",
        "difficulty": "medium",
        "answer_type": "eligibility",
    },
    {
        "question_id": "Q015",
        "category": "admissions_eligibility",
        "question": "Where do 1st-year B.E. KEA quota candidates report for physical admission verification at RVCE, and how much Skill Lab / balance fee must Karnataka students pay?",
        "reference_answer": "KEA quota candidates report at the Civil Engineering Department, 1st Floor, Room No. CE-205/204, RVCE with their KEA confirmation slip, verification slip, and original documents. Karnataka students pay Rs. 20,000 towards Skill Lab fees (Rs. 0 balance VTU fees) via DD in favour of The Principal, RV College of Engineering, payable at Bengaluru.",
        "expected_keywords": ["Civil Engineering Department", "CE-205", "20,000", "Skill Lab", "The Principal, RV College of Engineering"],
        "source_document": "2-KEA-QUOTA-ADMISSION-PROCESS-FEES-DETAILS-FOR-1ST-YEAR-B.E-2026-27-1.pdf (Page 1)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_45b8e54ffcbe_0001_001"],
        "anchor": "Report atCivil EngineeringDepartment,1stFloorRoomNo:CE-205/204",
        "difficulty": "medium",
        "answer_type": "procedural",
    },
    # --------------------------------------------------------------------------
    # Category 4: examinations_procedures (Q016 - Q020)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q016",
        "category": "examinations_procedures",
        "question": "Who is the Controller of Examination and who is the Deputy CoE at RVCE, and what are their official email addresses?",
        "reference_answer": "Dr. V. Anantharama is the Controller of Examination (coe@rvce.edu.in) and Dr. Avadhani D N is the Deputy CoE & Associate Professor of Physics (dy.coe@rvce.edu.in).",
        "expected_keywords": ["Dr. V. Anantharama", "coe@rvce.edu.in", "Dr. Avadhani D N", "dy.coe@rvce.edu.in"],
        "source_document": "Key Executives - RVCE Main (https://rvce.edu.in/about_us/key-executives/)",
        "source_chunk_ids": ["chk_doc_rvcesite_85c846dcd704_001", "chk_doc_rvcesite_85c846dcd704_002"],
        "anchor": "Dr. V. Anantharama Controller of Examination coe@rvce.edu.in",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q017",
        "category": "examinations_procedures",
        "question": "What examination and academic details are published under the B.E. Higher Semesters section on RVCE's Academic Circular page?",
        "reference_answer": "For B.E. students in their 3rd through 8th semesters, the Academic Circular page publishes internal assessment (CIE) and semester-end examination (SEE) timetables, course registration procedures, academic calendar updates, and details for degree/certificate verification.",
        "expected_keywords": ["3rd through 8th semesters", "CIE", "SEE", "course registration", "academic calendar", "certificate verification"],
        "source_document": "Academic Circular - RVCE Main (https://rvce.edu.in/academic-circular/)",
        "source_chunk_ids": ["chk_doc_rvcesite_434a86c2c605_001"],
        "anchor": "internal assessment (CIE) and semester-end examination (SEE) timetables",
        "difficulty": "easy",
        "answer_type": "list",
    },
    {
        "question_id": "Q018",
        "category": "examinations_procedures",
        "question": "What late fee fine applies to higher-semester B.E. fee payments after the due date, how do students pay online, and where must NEFT/RTGS receipts be emailed?",
        "reference_answer": "Students pay higher-semester fees online through the SAP student portal using their SAP Student ID and password. A late fine of Rs. 100 per day is levied after the due date. Students paying via NEFT/RTGS must email the transaction details to fee@rvce.edu.in with a CC to accounts@rvce.edu.in so an official receipt can be generated.",
        "expected_keywords": ["SAP", "Rs.100 per day", "fee@rvce.edu.in", "accounts@rvce.edu.in", "NEFT"],
        "source_document": "UG-Higher-Semester-Fee-Circular_2025.pdf (Page 1)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_22e61ca6413e_0001_001"],
        "anchor": "A fine of Rs.100 per day will be levied for the payment of fee after the due date",
        "difficulty": "medium",
        "answer_type": "procedural",
    },
    {
        "question_id": "Q019",
        "category": "examinations_procedures",
        "question": "What academic services and examination permissions are affected if higher-semester UG students do not clear their fees by the extended circular deadline?",
        "reference_answer": "Fee payment is directly linked to the issuance of certificates, generation of hall tickets, and eligibility to appear for practical and theory examinations; students who fail to pay within the extended deadline risk disruption to classes, examinations, and academic activities.",
        "expected_keywords": ["certificates", "hall tickets", "practical", "theory examinations", "10.10.2026"],
        "source_document": "Fee-payment-extension-circular-28.09.26.pdf (Page 1)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_8c1029cccf06_0001_001"],
        "anchor": "issuance of certificates, generation of hall tickets, and eligibility to appear for practical and theory examinations",
        "difficulty": "medium",
        "answer_type": "procedural",
    },
    {
        "question_id": "Q020",
        "category": "examinations_procedures",
        "question": "What is the 3-year structure for full-time Ph.D. research scholars at RVCE, and how many daily hours of structured research work are expected?",
        "reference_answer": "Year 1 covers enrollment, guide allocation, mandatory VTU coursework (Research Methodology and domain subjects), literature survey, and synopsis presentation; Year 2 covers experimental/theoretical research, data collection/simulation, progress seminars to RAC/Guide, and paper submission; Year 3 covers advanced analysis, VTU publications, thesis drafting and submission, and viva-voce. Full-time scholars are expected to perform a minimum of 4-6 hours of structured research work daily.",
        "expected_keywords": ["Year 1", "VTU coursework", "Research Methodology", "Year 2", "Year 3", "viva-voce", "4–6 hours"],
        "source_document": "Admissions - RVCE Main (https://rvce.edu.in/admissions/)",
        "source_chunk_ids": ["chk_doc_rvcesite_dc0a78db861d_004"],
        "anchor": "Minimum 4–6 hours of structured research work daily",
        "difficulty": "medium",
        "answer_type": "procedural",
    },
    # --------------------------------------------------------------------------
    # Category 5: campus_facilities (Q021 - Q025)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q021",
        "category": "campus_facilities",
        "question": "Since which year has the RVCE Library operated, how many resources does it house, and who is the Librarian?",
        "reference_answer": "The RVCE Library has served as an academic hub since 1963 with over 189,000 print and digital resources including e-books, international journals, and multimedia available both on-campus and remotely. Dr. Sridevi TR is the Librarian (librarian@rvce.edu.in).",
        "expected_keywords": ["1963", "189,000", "e-books", "Dr. Sridevi TR", "librarian@rvce.edu.in"],
        "source_document": "Library - RVCE Main & Key Executives - RVCE Main",
        "source_chunk_ids": ["chk_doc_rvcesite_a5cd4ffa48ef_001", "chk_doc_rvcesite_85c846dcd704_002"],
        "anchor": "Since 1963, our library has served as a premier academic hub with over 189,000 resources",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q022",
        "category": "campus_facilities",
        "question": "What is the name of the RVCE campus food court, how many people can it seat, and what food safety standards does it follow?",
        "reference_answer": "The RVCE food court is named Cafe Mingos. It spans two floors with indoor and outdoor seating for over 1,000 people, serves North Indian, South Indian, Chinese, burgers, sandwiches, chats, and beverages, and strictly adheres to FSSAI guidelines.",
        "expected_keywords": ["Cafe Mingos", "two floors", "1,000", "FSSAI"],
        "source_document": "Food Court - RVCE Main (https://rvce.edu.in/facilities/food-court/)",
        "source_chunk_ids": ["chk_doc_rvcesite_daf0f2087ad5_001"],
        "anchor": "Cafe Mingos, spans two floors with indoor and outdoor seating for over 1,000 people",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q023",
        "category": "campus_facilities",
        "question": "What outdoor sports, indoor games, and gymnasium amenities are available at RVCE's Sports and Gymnatorium?",
        "reference_answer": "Outdoor facilities include grounds and courts for cricket, football, basketball, volleyball, tennis, and athletics; indoor facilities include badminton, table tennis, chess, and carrom; the modern gymnasium offers fitness machines, free weights, cardio equipment, and professional trainers.",
        "expected_keywords": ["cricket", "football", "basketball", "badminton", "table tennis", "chess", "gymnasium"],
        "source_document": "Sports and Gymnatorium - RVCE Main (https://rvce.edu.in/facilities/sports_and_gymnatorium/)",
        "source_chunk_ids": ["chk_doc_rvcesite_9d4d935d817c_001"],
        "anchor": "cricket, football, basketball, volleyball, tennis and athletics",
        "difficulty": "easy",
        "answer_type": "list",
    },
    {
        "question_id": "Q024",
        "category": "campus_facilities",
        "question": "Are RVCE hostels located inside the campus, are rooms air-conditioned, what sharing options exist, and can students book hostels in advance?",
        "reference_answer": "Yes, all hostels are located within the RVCE campus. Rooms are not air-conditioned and are typically on a twin-sharing or triple-sharing basis. Hostel bookings can be made only after the final admission process on campus is completed; advance bookings before admission are not permitted.",
        "expected_keywords": ["within the college campus", "not air-conditioned", "twin-sharing", "triple-sharing", "after the final admission"],
        "source_document": "FAQ - RVCE Main (https://rvce.edu.in/about_us/faq/)",
        "source_chunk_ids": ["chk_doc_rvcesite_c521ba37e2ea_001"],
        "anchor": "Rooms are typically on a twin-sharing or triple-sharing basis",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q025",
        "category": "campus_facilities",
        "question": "What floor area and rooms are available in RVCE's Department of Placement & Training office?",
        "reference_answer": "The Placement Office spans 739 sq. mts and includes 1 Seminar Hall (70 seats with audio-video and Wi-Fi), 6 interview rooms, 2 Conference/Group Discussion rooms, a Placement Officer's room, staff room, pantry room, reception area, library, and LAN networking with 22 data points.",
        "expected_keywords": ["739", "70", "6 interview rooms", "2", "Seminar Hall", "22 data points"],
        "source_document": "RVCE Bengaluru | Placement & Training Opportunities (https://rvce.edu.in/placement_and_training/)",
        "source_chunk_ids": ["chk_doc_rvcesite_1b5147e2e506_002"],
        "anchor": "Placement office has total 739 Sq. mts floor area, consisting of 1 Seminar Hall of 70 seating capacity",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    # --------------------------------------------------------------------------
    # Category 6: student_services_activities (Q026 - Q030)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q026",
        "category": "student_services_activities",
        "question": "When was the IEEE RVCE Student Branch established, how many members does it have, and what activities does it conduct?",
        "reference_answer": "Established in 2017 with the support of the IEEE Bangalore Section, the IEEE RVCE Student Branch has over 250 members and organizes workshops, seminars, technical talks, webinars, research projects, and professional leadership activities.",
        "expected_keywords": ["2017", "IEEE Bangalore Section", "250", "workshops", "seminars"],
        "source_document": "IEEE RVCE - RVCE Main (https://rvce.edu.in/ieee-rvce/)",
        "source_chunk_ids": ["chk_doc_rvcesite_7327e55939ef_001"],
        "anchor": "Established in 2017 with the support of the IEEE Bangalore Section",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q027",
        "category": "student_services_activities",
        "question": "When was the RVCE NCC unit established, under which battalion does it operate, what is its sanctioned cadet strength, and how many parades are conducted each year?",
        "reference_answer": "The RVCE NCC unit was established in 2008 under the 6 Karnataka Battalion NCC with a sanctioned strength of 80 cadets (35 Senior Wing and 45 Senior Division). A total of 20 parades are scheduled on Saturdays and general holidays each academic year, covering drill, weapon training, map reading, theory classes, group discussions, and leadership development.",
        "expected_keywords": ["2008", "6 Karnataka Battalion", "80 cadets", "35", "45", "20 parades"],
        "source_document": "NCC - RVCE Main (https://rvce.edu.in/ncc/)",
        "source_chunk_ids": ["chk_doc_rvcesite_bb27ef4f7ce0_001"],
        "anchor": "established in 2008 and functions under the 6 Karnataka Battalion NCC",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    {
        "question_id": "Q028",
        "category": "student_services_activities",
        "question": "What is the motto of NSS at RVCE, when was NSS launched in India, and what is its primary goal?",
        "reference_answer": "The motto of NSS is 'Not Me But You'. Launched in 1969 (Gandhiji's Birth Centenary Year) under the Ministry of Youth Affairs & Sports, Govt. of India, NSS focuses on developing student personality and social and civic responsibility through community service.",
        "expected_keywords": ["Not Me But You", "1969", "Ministry of Youth Affairs", "community service"],
        "source_document": "National Service Scheme - NSS - RVCE Main (https://rvce.edu.in/national_service_scheme_nss/)",
        "source_chunk_ids": ["chk_doc_rvcesite_acb093cb2059_001"],
        "anchor": 'The Motto of NSS, "Not Me But You"',
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q029",
        "category": "student_services_activities",
        "question": "Which cultural clubs are listed under RVCE's Cultural Activities Team (CAT), and what is the mission of Kannada Sangha?",
        "reference_answer": "Cultural clubs under CAT include Alaap, TEDxRVCE, CARV (Kannada, English, Hindi), CubeX, SATTVA, Studio Zero, DebSoc, Rotaract Club, RAAG, QuizCorp, Footprints, F/6.3 Photography, Evoke, and Entrepreneurship Cell. Kannada Sangha celebrates and preserves Kannada language, literature, and culture through cultural/literary events and translating academic and professional content into Kannada.",
        "expected_keywords": ["Alaap", "TEDxRVCE", "DebSoc", "QuizCorp", "Kannada Sangha", "translating"],
        "source_document": "Cultural Teams - RVCE Main & KANNADA SANGHA - RVCE Main",
        "source_chunk_ids": ["chk_doc_rvcesite_382e47321a55_001", "chk_doc_rvcesite_999e05d085a4_001"],
        "anchor": "Cultural Activities Team (CAT) enhances student experience",
        "difficulty": "medium",
        "answer_type": "list",
    },
    {
        "question_id": "Q030",
        "category": "student_services_activities",
        "question": "How many hours does RVCE's Soft Skill Training Programme cover, and what corporate merit-cum-means scholarship support is facilitated by the Placement & Training Department?",
        "reference_answer": "The institutional Soft Skill Training Programme covers 72 hours spread over the 2nd and 3rd years of the Bachelor's degree (including 36 hours by external training partners). Placement & Training also facilitates corporate merit-cum-means scholarships worth Rs. 72,00,000 for approximately 110 beneficiaries from agencies like ABB, CTS, FFE, Devon, and Boeing.",
        "expected_keywords": ["72 Hours", "2nd & 3rd year", "36 hours", "72,00,000", "110", "ABB", "Boeing"],
        "source_document": "RVCE Bengaluru | Placement & Training Opportunities (https://rvce.edu.in/placement_and_training/)",
        "source_chunk_ids": ["chk_doc_rvcesite_1b5147e2e506_002"],
        "anchor": "total of 72 Hours of Training on the different dimensions of development",
        "difficulty": "medium",
        "answer_type": "factual",
    },
    # --------------------------------------------------------------------------
    # Category 7: policies_rules_regulations (Q031 - Q035)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q031",
        "category": "policies_rules_regulations",
        "question": "Under RVCE's Anti-Ragging Policy, what online undertaking is mandatory for students and parents, and which two websites provide it?",
        "reference_answer": "As per the 2013 Gazette of India, every student (from 1st year to final year) and their parent/guardian must submit an online anti-ragging undertaking and hand a copy to their counsellor. The two official portals are http://www.amanmovement.org/ and http://www.antiragging.in/Site/Affidavits_registration_form.aspx.",
        "expected_keywords": ["2013 Gazette of India", "counsellors", "amanmovement.org", "antiragging.in", "undertaking"],
        "source_document": "Anti-Ragging-RVCE2.pdf (Page 1)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_ab6a0396acb1_0001_001"],
        "anchor": "As per the 2013 Gazette of India, it is required to get the online anti-ragging undertaking",
        "difficulty": "easy",
        "answer_type": "procedural",
    },
    {
        "question_id": "Q032",
        "category": "policies_rules_regulations",
        "question": "Under which laws is ragging punishable according to RVCE's Anti-Ragging rules, and what institutional punishments apply to offenders?",
        "reference_answer": "Ragging is a criminal offence leading to non-bailable imprisonment punishable under Section 116 of the Karnataka Education Act, 1983 and Indian Penal Code (IPC) sections (such as 109-116, 302, 305, 306, 339-347, 354, 359, 368, 448, 451, 506). Institutional punishments include expulsion/suspension from college, hostel, or mess; embossing a bold ragging statement on University degree and conduct certificates; ineligibility for placements, hostel, scholarships, and concessions; and publishing photographs on notice boards and local newspapers.",
        "expected_keywords": ["Section 116", "Karnataka Education Act, 1983", "Indian Penal Code", "expelled", "BOLD letters", "placement services"],
        "source_document": "Anti-Ragging-RVCE2.pdf (Pages 1-2)",
        "source_chunk_ids": ["chk_doc_pdf_pdfpage_ab6a0396acb1_0002_001", "chk_doc_pdf_pdfpage_ab6a0396acb1_0001_001"],
        "anchor": "Karnataka Education Act, 1983, but also under various provisions",
        "difficulty": "medium",
        "answer_type": "list",
    },
    {
        "question_id": "Q033",
        "category": "policies_rules_regulations",
        "question": "What NAAC grade, CGPA, and UGC/VTU autonomous status validity are listed on RVCE's Statutory Approvals page?",
        "reference_answer": "RVCE's Statutory Approvals page lists NAAC Certification (2024-29) with an A+ grade and CGPA 3.39 on a 4.0 point scale, UGC & VTU Autonomy for 2024-33 (2033-34), UGC 2f & 12B approval, AICTE EOA Report 2026-27, and NBA approvals.",
        "expected_keywords": ["NAAC", "A+ grade", "3.39", "2024-29", "Autonomy", "2024-33", "AICTE"],
        "source_document": "Statutory approvals - RVCE Main (https://rvce.edu.in/statutory-approvals/)",
        "source_chunk_ids": ["chk_doc_rvcesite_e949664ab914_001"],
        "anchor": "NAAC Certification 2024-29 A+ grade CGPA 3.39 on 4.0 Point Scale",
        "difficulty": "easy",
        "answer_type": "factual",
    },
    {
        "question_id": "Q034",
        "category": "policies_rules_regulations",
        "question": "Which statutory committees are listed on RVCE's official Statutory Committees page?",
        "reference_answer": "RVCE's Statutory Committees page lists the Governing Body, Academic Council, Board of Studies, Finance Committee, Board of Appointment (Selection Committee), Functional Committees, and Board of Exam (BoE).",
        "expected_keywords": ["Governing Body", "Academic Council", "Board of Studies", "Finance Committee", "Board of Appointment", "Board of Exam"],
        "source_document": "Statutory Committees - RVCE Main (https://rvce.edu.in/statutory-committees/)",
        "source_chunk_ids": ["chk_doc_rvcesite_245b3c3829c5_001"],
        "anchor": "Governing Body",
        "difficulty": "easy",
        "answer_type": "list",
    },
    {
        "question_id": "Q035",
        "category": "policies_rules_regulations",
        "question": "Which institutional policies and governance documents are published on RVCE's Policies & Documents page?",
        "reference_answer": "The Policies & Documents page publishes Mandatory Disclosure, Statutory Approvals, Strategic Planning (2023-24 to 2027-28), Code of Conduct, Service Rules (RVEI Rule Book), Quality Policy, Research Policy, Green Audits Policy, Placement Policy, and Grievance Redressal Cell (GRC).",
        "expected_keywords": ["Mandatory Disclosure", "Code of Conduct", "Service Rules", "Quality Policy", "Research Policy", "Green Audits Policy", "Grievance Redressal"],
        "source_document": "Policies & Documents - RVCE Main (https://rvce.edu.in/about_us/policies-documents/)",
        "source_chunk_ids": ["chk_doc_rvcesite_0b9482f4778b_001"],
        "anchor": "Code of Conduct",
        "difficulty": "medium",
        "answer_type": "list",
    },
    # --------------------------------------------------------------------------
    # Category 8: multi_document_reasoning (Q036 - Q040)
    # --------------------------------------------------------------------------
    {
        "question_id": "Q036",
        "category": "multi_document_reasoning",
        "question": "Who leads the Department of Placement & Training at RVCE, who are the Associate Deans with their contact details, and how many interview rooms are in the Placement Office?",
        "reference_answer": "Dr. D. Ranganath is the Dean of Placement & Training (placement@rvce.edu.in, 080-6818-8269 / 9886130504). The Associate Deans are Dr. Shilpa D.R (adean.pnt1@rvce.edu.in, 8310360414) and Dr. Ramaa A (adean.pnt2@rvce.edu.in, 9886846831). The Placement Office has 6 interview rooms (plus 2 conference/GD rooms and a 70-seat seminar hall).",
        "expected_keywords": ["Dr. D. Ranganath", "Dr. Shilpa D.R", "Dr. Ramaa A", "placement@rvce.edu.in", "6 interview rooms"],
        "source_document": "RVCE Placement & Training + Key Executives",
        "source_chunk_ids": [
            "chk_doc_rvcesite_1b5147e2e506_001",
            "chk_doc_rvcesite_1b5147e2e506_002",
            "chk_doc_rvcesite_85c846dcd704_002",
        ],
        "anchor": "Dr. D. Ranganath",
        "difficulty": "hard",
        "answer_type": "multi_hop",
    },
    {
        "question_id": "Q037",
        "category": "multi_document_reasoning",
        "question": "Compare the total balance fees payable at RVCE during 1st-year B.E. admission for Karnataka students admitted through KEA Quota versus COMED-K Quota, and specify the Demand Draft beneficiary.",
        "reference_answer": "For students who studied in Karnataka, KEA Quota candidates pay Rs. 20,000 at RVCE (Rs. 20,000 Skill Lab fees + Rs. 0 balance VTU fees), whereas COMED-K Quota candidates pay Rs. 32,320 at RVCE (Rs. 20,000 Skill Lab fees + Rs. 12,320 VTU fees). For both quotas, the DD is drawn in favour of The Principal, RV College of Engineering, payable at Bengaluru.",
        "expected_keywords": ["20,000", "32,320", "12,320", "Skill Lab", "The Principal, RV College of Engineering"],
        "source_document": "2-KEA-QUOTA & 3-COMEDK-QUOTA 1st Year B.E. Admission PDFs (2026-27)",
        "source_chunk_ids": [
            "chk_doc_pdf_pdfpage_45b8e54ffcbe_0001_001",
            "chk_doc_pdf_pdfpage_3cf33e4e9fa5_0001_001",
        ],
        "anchor": "DD tobe taken for Rs.20,000/-",
        "difficulty": "hard",
        "answer_type": "multi_hop",
    },
    {
        "question_id": "Q038",
        "category": "multi_document_reasoning",
        "question": "For a newly admitted RVCE student seeking hostel accommodation and college bus transport, what are the Boys and Girls hostel contact numbers, the hostel booking policy, and the regular college bus fee?",
        "reference_answer": "Boys Hostel contact is 080-68188256 and Girls Hostel contacts are 080-68188165 and 080-68188166. Hostel rooms (twin/triple sharing, non-AC, on campus) can only be booked after completing final admission on campus (no advance bookings). The regular college bus fee is Rs. 40,000 (Rs. 10,500 for girls staying at Krishna Garden Hostel) via DD favouring RV COLLEGE OF ENGINEERING, payable at Bangalore.",
        "expected_keywords": ["080-68188256", "080-68188165", "40,000", "10,500", "Krishna Garden Hostel", "after the final admission"],
        "source_document": "KEA Admission PDF (Page 2) + FAQ - RVCE Main",
        "source_chunk_ids": [
            "chk_doc_pdf_pdfpage_45b8e54ffcbe_0002_001",
            "chk_doc_rvcesite_c521ba37e2ea_001",
        ],
        "anchor": "Rs. 40,000/-",
        "difficulty": "hard",
        "answer_type": "multi_hop",
    },
    {
        "question_id": "Q039",
        "category": "multi_document_reasoning",
        "question": "Compare the founding years of RVCE's Computer Science & Engineering and Aerospace Engineering departments, and name the Dean-CSE Cluster and Head of Aerospace Engineering with their email addresses.",
        "reference_answer": "Computer Science & Engineering was established in 1984 (with Dr. Ramakanth Kumar P as Dean-CSE Cluster, dean.csecluster@rvce.edu.in), while Aerospace Engineering was established in 2015 (with Dr. Supreeth R as Head of Department, hod.ae@rvce.edu.in).",
        "expected_keywords": ["1984", "2015", "Dr. Ramakanth Kumar P", "dean.csecluster@rvce.edu.in", "Dr. Supreeth R", "hod.ae@rvce.edu.in"],
        "source_document": "CSE About + Aerospace About + Key Executives - RVCE Main",
        "source_chunk_ids": [
            "chk_doc_rvcesite_462415ab256b_001",
            "chk_doc_rvcesite_7de343c28fdb_001",
            "chk_doc_rvcesite_85c846dcd704_001",
        ],
        "anchor": "Established in 2015 with a vision to nurture future Aerospace Leaders",
        "difficulty": "hard",
        "answer_type": "multi_hop",
    },
    {
        "question_id": "Q040",
        "category": "multi_document_reasoning",
        "question": "How do Demand Draft beneficiary names differ between COMED-K/CET quota and Management quota in the higher-semester fee circular, and who is the Dean-Academics to contact for academic queries?",
        "reference_answer": "In the higher-semester fee circular, COMED-K and CET quota tuition and other fees are drawn in favour of 'R V College of Engineering', whereas Management quota tuition fees are drawn in favour of 'Rashtreeya Sikshana Samithi Trust' and Management quota other fees are drawn in favour of 'The Principal R V College of Engineering'. For academic queries, Dr. M.V. Renukadevi is the Dean-Academics (dean.academics@rvce.edu.in).",
        "expected_keywords": ["Rashtreeya Sikshana Samithi Trust", "The Principal R V College of Engineering", "Dr. M.V. Renukadevi", "dean.academics@rvce.edu.in"],
        "source_document": "UG-Higher-Semester-Fee-Circular_2025.pdf + Key Executives - RVCE Main",
        "source_chunk_ids": [
            "chk_doc_pdf_pdfpage_22e61ca6413e_0001_001",
            "chk_doc_rvcesite_85c846dcd704_001",
        ],
        "anchor": "RashtreeyaSikshanaSamithiTrust",
        "difficulty": "hard",
        "answer_type": "multi_hop",
    },
]


# ==============================================================================
# 40 Clearly Labelled Synthetic Shifted Queries (Phase C - Controlled Drift)
# ==============================================================================
# Strictly within the RVCE campus knowledge domain, intentionally shifted in:
#   - Length & complexity (compound multi-part queries, ~50-75 words vs ~20 words baseline)
#   - Topic proportions (concentrated in placements, admission fee structures,
#     departmental research/accreditation, and examination governance)
#   - Multi-entity & technical keyword density
# These are NOT forced to trigger drift; River ADWIN & KSWIN evaluate them honestly.

SHIFTED_QUERIES: list[dict[str, str]] = [
    {
        "query_id": "SQ001",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_fee_comparison",
        "query": "As a prospective 2026-27 engineering applicant comparing KEA government quota, COMED-K merit quota, and Management quota admissions at RV College of Engineering Bengaluru, could you provide a detailed breakdown of the mandatory reporting room in the Civil Engineering department, Skill Lab fees, VTU balance fees, Demand Draft beneficiary names, and required original certificates for Karnataka and non-Karnataka students?",
    },
    {
        "query_id": "SQ002",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_placement_profile",
        "query": "Could you summarize the complete placement, training, and career readiness ecosystem at RV College of Engineering, specifically detailing the 72-hour Soft Skill Training Programme across the second and third years, pre-placement talks, corporate merit-cum-means scholarships from ABB, CTS, FFE, Devon, and Boeing, and the contact details for Dean Placement Dr. D. Ranganath and the Associate Deans?",
    },
    {
        "query_id": "SQ003",
        "category": "academic_departments",
        "shift_type": "long_multi_department_comparison",
        "query": "When evaluating computer-cluster undergraduate engineering branches at RV College of Engineering Bengaluru, how do the Department of Computer Science and Engineering, the rebranded CSE Artificial Intelligence and Machine Learning department, and the Information Science and Engineering department compare in terms of establishment years, sanctioned student intake, industry partnerships with IBM, Cisco, Nvidia, Microsoft, and average placement packages?",
    },
    {
        "query_id": "SQ004",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_exam_fee_compliance",
        "query": "For higher-semester undergraduate B.E. students in the third, fifth, and seventh semesters and postgraduate M.Tech and MCA students at RVCE, what are the exact SAP Fiori student portal payment steps, Rs. 100 per day late fee penalty rules, NEFT and RTGS receipt reconciliation email instructions to fee@rvce.edu.in and accounts@rvce.edu.in, and examination hall ticket consequences for unpaid dues?",
    },
    {
        "query_id": "SQ005",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_statutory_compliance",
        "query": "With reference to RVCE's statutory approvals, autonomous status under UGC and VTU Belagavi, NAAC A+ accreditation CGPA 3.39 for 2024-29, NBA programme accreditations, and mandatory anti-ragging compliance under the 2013 Gazette of India and Section 116 of the Karnataka Education Act 1983, what mandatory affidavits and institutional penalties apply to first-year and senior students?",
    },
    {
        "query_id": "SQ006",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_management_quota",
        "query": "For parents and candidates applying directly under the 2026-27 first-year B.E. Management Quota at RV College of Engineering without brokers or consultants, what separate subject-wise minimum marks are required in 10th Science and Mathematics, 11th Physics and Maths, and 12th standard, and how do total four-year tuition fees compare across CSE, CSE AI/ML, CSE Cyber Security, CSE Data Science, ECE, and Aerospace Engineering?",
    },
    {
        "query_id": "SQ007",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_placement_infrastructure",
        "query": "Could you detail the physical infrastructure, digital networking, and student mentoring services inside RVCE's 739 square metre Department of Placement & Training office, including the 70-seat Wi-Fi seminar hall, six interview rooms, two conference and group discussion rooms, 22 LAN data points, higher education counselling for CAT and GMAT, and corporate placement office contact numbers?",
    },
    {
        "query_id": "SQ008",
        "category": "academic_departments",
        "shift_type": "long_multi_part_pg_research_programs",
        "query": "For graduates considering postgraduate M.Tech, MCA, M.Sc. by Research, or full-time Ph.D. programmes affiliated with Visvesvaraya Technological University Belagavi at RV College of Engineering, what are the sanctioned intake numbers, NBA accreditation timelines, PGCET admission reporting steps in Civil Engineering Room CE-205, three-year Ph.D. coursework and viva-voce milestones, and daily four-to-six hour research expectations?",
    },
    {
        "query_id": "SQ009",
        "category": "campus_facilities",
        "shift_type": "long_multi_part_campus_logistics",
        "query": "For outstation first-year students relocating to RV College of Engineering on Mysuru Road in Bengaluru 560059, what are the exact BMTC bus and Namma Metro Pattanagere station routes, distances from Kengeri Railway Station and Kempegowda Bus Stand, on-campus twin and triple sharing non-AC hostel rules, Boys and Girls hostel phone numbers, and Rs. 40,000 regular college bus fee details?",
    },
    {
        "query_id": "SQ010",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_governance_committees",
        "query": "Which statutory bodies and institutional policy documents govern academic quality, faculty recruitment, examination standards, and student grievance redressal at RV College of Engineering, specifically referencing the Governing Body, Academic Council, Board of Studies, Board of Exam, Finance Committee, Code of Conduct, RVEI Service Rules, Quality Policy, Research Policy, Green Audits Policy, and Grievance Redressal Cell?",
    },
    {
        "query_id": "SQ011",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_lateral_nri_admission",
        "query": "How do admission eligibility rules and campus reporting procedures differ between Diploma Lateral Entry candidates applying to third-semester B.E. through KEA DCET counselling versus CIWG, PIO, OCI, and NRI supernumerary quota candidates applying to first-year B.E., including minimum qualifying aggregate percentages, UGC or AIU equivalence certificates for non-Indian boards, and Rs. 66,120 Demand Draft requirements?",
    },
    {
        "query_id": "SQ012",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_exam_officials_circulars",
        "query": "Who are the key academic and examination administrators at RV College of Engineering—including Principal Dr. K.N. Subramanya, Vice-Principal Dr. K.S Geetha, Dean Academics Dr. M.V. Renukadevi, Controller of Examination Dr. V. Anantharama, and Deputy CoE Dr. Avadhani D N—and what CIE, SEE, supplementary semester DX registration, and fast-track circulars are published for B.E. students?",
    },
    {
        "query_id": "SQ013",
        "category": "academic_departments",
        "shift_type": "long_multi_part_circuit_core_departments",
        "query": "Compare the academic heritage, VTU affiliation, autonomous curriculum structure, laboratory infrastructure, and research focus of RVCE's Electronics and Communication Engineering department established in 1972, Chemical Engineering department established in 1982, Biotechnology department established in 2002, and Aerospace Engineering department established in 2015, along with their respective Heads of Department and contact emails.",
    },
    {
        "query_id": "SQ014",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_technical_cultural_clubs",
        "query": "Beyond classroom academics at RV College of Engineering, what student technical chapters, innovative engineering teams, national service units, and cultural clubs are active on campus, specifically comparing IEEE RVCE with over 250 members, Ashwa Racing, Team Antariksh, ASTRA Robotics, NCC under 6 Karnataka Battalion, NSS 'Not Me But You', Kannada Sangha, and CAT clubs like TEDxRVCE and DebSoc?",
    },
    {
        "query_id": "SQ015",
        "category": "campus_facilities",
        "shift_type": "long_multi_part_library_dining_sports",
        "query": "Could you give a comprehensive overview of student life facilities at RVCE Bengaluru, detailing the central library established in 1963 with over 189,000 print and digital resources headed by Librarian Dr. Sridevi TR, the two-floor 1,000-seat FSSAI-compliant Cafe Mingos food court, and the outdoor, indoor, and modern gymnasium amenities at the Sports and Gymnatorium?",
    },
    {
        "query_id": "SQ016",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_comedk_vs_kea_docs",
        "query": "When completing physical document verification for 1st-year B.E. admission at RVCE Civil Engineering Department Room CE-205, what exact mandatory documents must KEA and COMED-K candidates carry, including confirmation slips, original 10th and 12th marks cards, transfer and migration certificates, Aadhaar and parent PAN photocopies, passport photographs, and Demand Drafts payable at Bengaluru?",
    },
    {
        "query_id": "SQ017",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_fee_extension_consequences",
        "query": "Referring to RVCE's higher-semester UG fee extension circulars for second-year third-semester, third-year fifth-semester, and fourth-year seventh-semester B.E. students, what are the extended payment cut-off dates, HoD follow-up reporting obligations for defaulters, NEFT/RTGS reconciliation email requirements, and restrictions on attending classes, laboratory exams, theory examinations, and obtaining hall tickets or certificates?",
    },
    {
        "query_id": "SQ018",
        "category": "academic_departments",
        "shift_type": "long_multi_part_research_ecosystem",
        "query": "How does RV College of Engineering support interdisciplinary research and industry consultancy across domains like quantum technologies, electric vehicles, hydrogen technologies, IC design, 5G, and AI/ML, considering its over 75% PhD faculty strength, Rs. 10 crores in government-sponsored projects, Rs. 16 crores in consultancy, 4,500 Scopus/Web of Science publications, 46 granted patents, and 20 Centres of Excellence?",
    },
    {
        "query_id": "SQ019",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_ncc_nss_activities",
        "query": "Compare the organizational structure, training schedules, and student civic engagement activities of RVCE's National Cadet Corps (NCC) unit established in 2008 with 80 sanctioned Senior Wing and Senior Division cadets conducting 20 Saturday parades against the National Service Scheme (NSS) launched in 1969 under the Ministry of Youth Affairs & Sports and AICTE-SPICES Science Forum events.",
    },
    {
        "query_id": "SQ020",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_antiragging_awareness",
        "query": "What proactive anti-ragging awareness measures, orientation sessions with the local Inspector of Police, statutory UGC/AICTE/VTU regulations, online affidavit portals at amanmovement.org and antiragging.in, and criminal IPC and Karnataka Education Act penalties does RV College of Engineering enforce to maintain a ragging-free campus, hostel, and placement ecosystem?",
    },
    {
        "query_id": "SQ021",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_jee_cutoff_faq",
        "query": "For prospective engineering students reviewing RVCE admission FAQs, please clarify whether RVCE conducts a separate university entrance exam or accepts JEE Mains scores, where official KEA and COMED-K cut-off ranks are displayed online and on campus notice boards, how government versus management quota tuition fee structures are published, and whether advance hostel booking before final admission is allowed.",
    },
    {
        "query_id": "SQ022",
        "category": "academic_departments",
        "shift_type": "long_multi_part_mca_cse_comparison",
        "query": "Compare RVCE's Department of Master of Computer Applications established in 1997—with its two-year autonomous curriculum, four NBA accreditations up to 2026, 120 intake, 96% internship conversion rate, and four ICT-enabled smart classrooms—against the Department of Computer Science and Engineering established in 1984 with its Data Science, Cyber Security, and AI/ML specialisations and Nvidia GPU research centre.",
    },
    {
        "query_id": "SQ023",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_alumni_placement_network",
        "query": "How do RVCE's global Alumni Network on Alma Connect—with international chapters across Bengaluru, San Francisco, New York, London, Singapore, Germany, and Sydney plus notable alumni in civil services, defence, and entrepreneurship—and the Department of Placement & Training work together to support student mentoring, corporate recruitment, higher studies counselling, and career development?",
    },
    {
        "query_id": "SQ024",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_autonomous_guidelines_nad",
        "query": "Under RVCE's Academics and Examinations framework, how do the UG Autonomous Guidelines, Dean PG Handbook 2024 Scheme, Skill Labs experiential learning programme, National Academic Depository (NAD) certificate repository, and semester academic calendars work together to regulate grading systems, CIE assessments, SEE examinations, and supplementary DX course registrations?",
    },
    {
        "query_id": "SQ025",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_pg_mtech_mca_admission",
        "query": "What is the complete step-by-step campus admission procedure for 1st-year M.Tech and MCA candidates allotted seats through PGCET or Management Quota at RVCE for 2026-27, covering KEA confirmation and verification slips, OTP mobile numbers, reporting at Civil Engineering Room CE-205/204, downloading admission orders in Computer Lab CE-206, cashier DD submission, and class commencement schedules?",
    },
    {
        "query_id": "SQ026",
        "category": "campus_facilities",
        "shift_type": "long_multi_part_hostel_transport_timings",
        "query": "For daily commuters and residential hostel students at RV College of Engineering Bengaluru, what are the official Monday-to-Friday 9:00 AM to 5:00 PM and 2nd/4th/5th Saturday 9:00 AM to 1:45 PM college timings, regular college bus fees of Rs. 40,000, Krishna Garden Girls Hostel bus fees of Rs. 10,500, and admission enquiry office working hours on weekdays and Saturdays?",
    },
    {
        "query_id": "SQ027",
        "category": "academic_departments",
        "shift_type": "long_multi_part_all_ug_pg_programmes",
        "query": "Could you review the breadth of undergraduate B.E. and postgraduate M.Tech and MCA engineering programmes offered at RV College of Engineering Bengaluru, highlighting circuit branches like ECE, EEE, EIE, and ETC alongside non-circuit branches like Aerospace, Biotechnology, Chemical, Civil, Industrial Engineering and Management, and Mechanical Engineering, plus their Dean PG Studies contacts?",
    },
    {
        "query_id": "SQ028",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_dd_beneficiary_audit",
        "query": "When preparing Demand Drafts for tuition fees, skill lab fees, VTU balance fees, management quota other fees, and college bus transportation charges at RV College of Engineering, what exact beneficiary names—such as R V College of Engineering, The Principal RV College of Engineering, or Rashtreeya Sikshana Samithi Trust—apply to CET, COMED-K, CIWG/PIO/OCI, and Management quotas?",
    },
    {
        "query_id": "SQ029",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_placement_dept_outcomes",
        "query": "What corporate placement outcomes and industry recruiter engagements are highlighted across RVCE's Computer Science, Information Science (averaging Rs. 18 LPA with Cisco, Amazon, Intel, Adobe, and Microsoft), MCA (80% three-year placement record and 96% internship conversion), and national media reports of RVCE students securing Rs. 1 crore annual packages?",
    },
    {
        "query_id": "SQ030",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_nri_pg_fee_portals",
        "query": "Compare the SAP student portal online payment windows, Rs. 100 per day overdue fine policies, NEFT/RTGS/DD fallback instructions, and mandatory email reconciliation workflows specified in RVCE's 2025-26 fee circulars for higher-semester B.E. students, second-year third-semester NRI quota B.E. students, and third-semester M.Tech and MCA postgraduate students.",
    },
    {
        "query_id": "SQ031",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_gm_scst_eligibility",
        "query": "What are the exact qualifying examination requirements, compulsory Physics and Mathematics rules, optional Chemistry/Biotechnology/Biology/Computer Science/Electronics substitution clauses, and minimum 45% General Merit versus 40% Karnataka SC/ST/OBC (Cat-I, 2A, 2B, 3A, 3B) aggregate thresholds for four-year B.E. and lateral entry DCET admissions at RV College of Engineering?",
    },
    {
        "query_id": "SQ032",
        "category": "academic_departments",
        "shift_type": "long_multi_part_ise_cse_ai_labs",
        "query": "How do the Computer Science cluster departments at RVCE—CSE, CSE (AI & ML), CSE (Data Science), CSE (Cyber Security), and ISE—integrate industry-sponsored research labs, VTU-recognized research centres, CISCO/IBM/Nvidia/Microsoft/HP partnerships, and programme coordinators Dr. Soumya A and Dr. Minal Moharir to prepare students for high-performance computing, NLP, and cybersecurity careers?",
    },
    {
        "query_id": "SQ033",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_naac_nba_aicte_autonomy",
        "query": "What official statutory accreditations and institutional approvals validate degree quality at RV College of Engineering Bengaluru, detailing UGC 2(f) and 12(B) recognition, UGC and VTU autonomous status through 2033-34, AICTE Extension of Approval for 2026-27, NAAC A+ certification with 3.39 CGPA for 2024-29, and department-wise NBA accreditations across UG and PG programmes?",
    },
    {
        "query_id": "SQ034",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_science_forum_events",
        "query": "What student-driven technical, sports, and community outreach events were organized under the AICTE-SPICES Science Forum banner at RV College of Engineering—including Science Day Celebration, Plantation Programme, Quiz Competition, Badminton Tournament, Cricstars' League, Strikers' League, Technocreativity-2022, and Experiential Learning for School Kids—and how many participants attended the largest events?",
    },
    {
        "query_id": "SQ035",
        "category": "campus_facilities",
        "shift_type": "long_multi_part_campus_facilities_index",
        "query": "Looking across RVCE's sustainable campus infrastructure directory, what essential on-campus services—including Cafe Mingos food court, the 1963 central library, Sports and Gymnatorium, Auditorium and Seminar Halls, Health Centre, Bank, Post Office, Transport, Hostels, Campus IT Infrastructure, and department ICT classrooms—are available to students and faculty, and who is the Associate Campus Director for Facilities?",
    },
    {
        "query_id": "SQ036",
        "category": "examinations_procedures",
        "shift_type": "long_multi_part_first_year_exam_schedule",
        "query": "What foundational first-year B.E. examination and academic schedule circulars are issued on RVCE's B.E. First Year Academic Circulars portal, including CIE I and CIE II test schedules, Physics Cycle and Chemistry Cycle timetables, induction programme updates, VTU/Autonomous scheme notices, and supplementary semester DX (NSSR & NSAR) registration rules for year-back students?",
    },
    {
        "query_id": "SQ037",
        "category": "admissions_eligibility",
        "shift_type": "long_multi_part_non_karnataka_foreign_fees",
        "query": "For non-Karnataka Indian students and students who studied outside Indian boards allotted seats at RV College of Engineering via KEA or COMED-K quotas, how do balance VTU fees and total admission-time Demand Draft amounts (Rs. 21,800, Rs. 33,800, Rs. 34,120, and Rs. 46,120) compare, and what mandatory AIU, UGC, and VTU Belagavi equivalence certificates are required?",
    },
    {
        "query_id": "SQ038",
        "category": "academic_departments",
        "shift_type": "long_multi_part_leadership_deans_directory",
        "query": "Could you compile a complete executive leadership directory of RV College of Engineering's academic, research, student affairs, continuing education, global partnerships, and PG studies deans—including Dr. M.V. Renukadevi, Dr. B.M. Sagar, Dr. M Uttara Kumari, Dr. K Sreelakshmi, Dr. Radhakrishna, Dr. M Krishna, and Dr. J R Nataraj—along with their roles and institutional email addresses?",
    },
    {
        "query_id": "SQ039",
        "category": "policies_rules_regulations",
        "shift_type": "long_multi_part_antiragging_legal_penalties",
        "query": "Under RVCE's zero-tolerance Anti-Ragging Policy grounded in Supreme Court, UGC, AICTE, Government of Karnataka, and VTU mandates, how is ragging legally defined, which Indian Penal Code sections and Karnataka Education Act provisions apply, why is the enquiry committee's decision final, and how do degree certificate embossing and placement/scholarship disqualification affect offending students?",
    },
    {
        "query_id": "SQ040",
        "category": "student_services_activities",
        "shift_type": "long_multi_part_cultural_kannada_sangha",
        "query": "How do RVCE's Cultural Activities Team (CAT)—overseen by Associate Dean Dr. Rajalakshmi Mudbidre—and student clubs such as Kannada Sangha, Alaap, CARV Theatre in Kannada, English, and Hindi, RAAG, Footprints, F/6.3 Photography, Rotaract Club, and Entrepreneurship Cell foster holistic student development, cultural heritage preservation, and open club participation without entrance exams?",
    },
]


def build_datasets() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    chunk_index = load_chunk_index(CHUNKS_PATH)
    records: list[dict[str, Any]] = []
    seen_questions: set[str] = set()
    category_counts: dict[str, int] = {}

    for spec in BENCHMARK_SPECS:
        q_norm = normalize_ws(spec["question"]).lower()
        if q_norm in seen_questions:
            raise ValueError(f"Duplicate question detected: {spec['question_id']}")
        seen_questions.add(q_norm)

        excerpt = extract_verified_excerpt(
            chunk_index=chunk_index,
            chunk_ids=spec["source_chunk_ids"],
            anchor_phrase=spec["anchor"],
        )

        rec = {
            "question_id": spec["question_id"],
            "category": spec["category"],
            "question": spec["question"],
            "reference_answer": spec["reference_answer"],
            "expected_keywords": spec["expected_keywords"],
            "source_document": spec["source_document"],
            "source_chunk_ids": spec["source_chunk_ids"],
            "source_excerpt": excerpt,
            "difficulty": spec["difficulty"],
            "answer_type": spec["answer_type"],
            "verification_status": "verified",
            "dataset_version": DATASET_VERSION,
        }
        records.append(rec)
        category_counts[spec["category"]] = category_counts.get(spec["category"], 0) + 1

    if len(records) != 40:
        raise ValueError(f"Expected 40 benchmark records, got {len(records)}")
    if len(SHIFTED_QUERIES) != 40:
        raise ValueError(f"Expected 40 shifted queries, got {len(SHIFTED_QUERIES)}")

    # Write Benchmark CSV & JSON
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = BENCHMARK_DIR / "benchmark_40.csv"
    json_path = BENCHMARK_DIR / "benchmark_40.json"

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for r in records:
            row = dict(r)
            row["expected_keywords"] = "; ".join(r["expected_keywords"])
            row["source_chunk_ids"] = "; ".join(r["source_chunk_ids"])
            writer.writerow(row)

    json_payload = {
        "dataset_name": "RVCE Campus Information Assistant Unified 40-Question Benchmark",
        "dataset_version": DATASET_VERSION,
        "total_questions": len(records),
        "category_distribution": category_counts,
        "corpus_source": "data/chunks/campus_chunks.jsonl (Qdrant collection: rvce_campus_knowledge)",
        "verification_summary": "100% programmatically verified against indexed campus chunks",
        "questions": records,
    }
    with json_path.open("w", encoding="utf-8") as fh:
        json.dump(json_payload, fh, indent=2, ensure_ascii=False)

    # Write Drift Datasets (Baseline, Normal Replay, Synthetic Shifted)
    DRIFT_DIR.mkdir(parents=True, exist_ok=True)
    drift_fields = [
        "query_id",
        "source_question_id",
        "category",
        "question",
        "traffic_type",
        "is_synthetic",
        "shift_type",
        "dataset_version",
    ]

    def write_drift_csv(path: Path, rows: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=drift_fields)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

    baseline_rows = [
        {
            "query_id": f"BL_{r['question_id']}",
            "source_question_id": r["question_id"],
            "category": r["category"],
            "question": r["question"],
            "traffic_type": "baseline",
            "is_synthetic": "false",
            "shift_type": "none",
            "dataset_version": DATASET_VERSION,
        }
        for r in records
    ]
    write_drift_csv(DRIFT_DIR / "baseline_queries.csv", baseline_rows)

    replay_rows = [
        {
            "query_id": f"RP_{r['question_id']}",
            "source_question_id": r["question_id"],
            "category": r["category"],
            "question": r["question"],
            "traffic_type": "normal_replay",
            "is_synthetic": "false",
            "shift_type": "none",
            "dataset_version": DATASET_VERSION,
        }
        for r in records
    ]
    write_drift_csv(DRIFT_DIR / "normal_replay_queries.csv", replay_rows)

    shifted_rows = [
        {
            "query_id": sq["query_id"],
            "source_question_id": "SYNTHETIC_DOMAIN_SHIFT",
            "category": sq["category"],
            "question": sq["query"],
            "traffic_type": "drift_simulation",
            "is_synthetic": "true",
            "shift_type": sq["shift_type"],
            "dataset_version": DATASET_VERSION,
        }
        for sq in SHIFTED_QUERIES
    ]
    write_drift_csv(DRIFT_DIR / "shifted_queries.csv", shifted_rows)

    print(f"[OK] Built and verified {len(records)} benchmark questions -> {csv_path} & {json_path}")
    print(f"[OK] Category balance: {json.dumps(category_counts)}")
    print(f"[OK] Built drift datasets -> baseline (40), normal_replay (40), shifted (40) in {DRIFT_DIR}")
    return records, shifted_rows


if __name__ == "__main__":
    try:
        build_datasets()
    except Exception as exc:
        print(f"[ERROR] Dataset build failed: {exc}", file=sys.stderr)
        sys.exit(1)
