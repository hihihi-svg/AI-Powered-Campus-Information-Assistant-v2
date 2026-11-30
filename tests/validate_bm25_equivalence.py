"""Rigorous 100-Query BM25 Equivalence and Latency Validation Script.
Validates that inverted index BM25 produces mathematically identical rankings
and scores to the baseline BM25 implementation while measuring CPU latency reduction.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

# Ensure project root is in path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common import ROOT, read_jsonl

def tokenize_for_bm25(text: str) -> list[str]:
    clean = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    return [t.lower() for t in clean.split() if len(t) >= 2]

class BaselineBM25Retriever:
    """Original implementation: scans all documents for each token."""
    def __init__(self, chunks: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks = chunks
        self.corpus_size = len(chunks)
        self.doc_lens = []
        self.doc_freqs = defaultdict(int)
        self.term_freqs = []

        total_tokens = 0
        for chunk in chunks:
            text = f"{chunk.get('title', '')} {chunk.get('content') or chunk.get('text') or ''}"
            tokens = tokenize_for_bm25(text)
            doc_len = len(tokens)
            self.doc_lens.append(doc_len)
            total_tokens += doc_len

            tf = defaultdict(int)
            for t in tokens:
                tf[t] += 1
            self.term_freqs.append(tf)
            for t in tf:
                self.doc_freqs[t] += 1

        self.avg_doc_len = (total_tokens / self.corpus_size) if self.corpus_size > 0 else 0.0

    def query(self, query_str: str, top_k: int = 20) -> list[dict[str, Any]]:
        tokens = tokenize_for_bm25(query_str)
        if not tokens or self.corpus_size == 0:
            return []

        scores = [0.0] * self.corpus_size
        for token in tokens:
            df = self.doc_freqs.get(token, 0)
            if df == 0:
                continue
            idf = math.log(1.0 + (self.corpus_size - df + 0.5) / (df + 0.5))
            for i in range(self.corpus_size):
                tf = self.term_freqs[i].get(token, 0)
                if tf == 0:
                    continue
                doc_len = self.doc_lens[i]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / (self.avg_doc_len or 1.0)))
                score = idf * (tf * (self.k1 + 1.0)) / denom
                scores[i] += score

        results = []
        for i, score in enumerate(scores):
            if score <= 0.0:
                continue
            results.append({
                "chunk_id": self.chunks[i]["chunk_id"],
                "score": float(score),
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

class InvertedBM25Retriever:
    """Optimized implementation: uses inverted posting lists."""
    def __init__(self, chunks: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks = chunks
        self.corpus_size = len(chunks)
        self.doc_lens = []
        self.doc_freqs = defaultdict(int)
        self.inverted_index: dict[str, list[tuple[int, int]]] = defaultdict(list)

        total_tokens = 0
        for i, chunk in enumerate(chunks):
            text = f"{chunk.get('title', '')} {chunk.get('content') or chunk.get('text') or ''}"
            tokens = tokenize_for_bm25(text)
            doc_len = len(tokens)
            self.doc_lens.append(doc_len)
            total_tokens += doc_len

            tf = defaultdict(int)
            for t in tokens:
                tf[t] += 1

            for t, count in tf.items():
                self.doc_freqs[t] += 1
                self.inverted_index[t].append((i, count))

        self.avg_doc_len = (total_tokens / self.corpus_size) if self.corpus_size > 0 else 0.0

    def query(self, query_str: str, top_k: int = 20) -> list[dict[str, Any]]:
        tokens = tokenize_for_bm25(query_str)
        if not tokens or self.corpus_size == 0:
            return []

        scores = [0.0] * self.corpus_size
        for token in tokens:
            postings = self.inverted_index.get(token)
            if not postings:
                continue
            df = self.doc_freqs.get(token, 0)
            idf = math.log(1.0 + (self.corpus_size - df + 0.5) / (df + 0.5))

            for i, tf in postings:
                doc_len = self.doc_lens[i]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / (self.avg_doc_len or 1.0)))
                score = idf * (tf * (self.k1 + 1.0)) / denom
                scores[i] += score

        results = []
        for i, score in enumerate(scores):
            if score <= 0.0:
                continue
            results.append({
                "chunk_id": self.chunks[i]["chunk_id"],
                "score": float(score),
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

# 100 representative queries
QUERY_BANK_100 = [
    "Who is the principal of RVCE?",
    "What are the CSE department details?",
    "What clubs are available at RVCE?",
    "Explain the admission process for B.E. programs.",
    "What are the placement statistics in RVCE?",
    "Fee payment extension circular 2026",
    "Information science and engineering syllabus and faculty",
    "Electronics and communication department labs and research",
    "Mechanical engineering faculty list",
    "Civil engineering placement records and companies visited",
    "Chemical engineering cutoff rank KCET COMEDK",
    "Biotechnology department curriculum and achievements",
    "Aerospace engineering courses offered",
    "Hostel fee structure and room allocation rules",
    "Library working hours and book borrowing limit",
    "Sports facilities badminton basketball ground gym",
    "Canteen menu timings and food outlets on campus",
    "Bus transport routes and transportation fee",
    "M.Tech programs offered and eligibility criteria",
    "MCA department placement statistics average salary package",
    "MBA admission cutoff and fee details",
    "Dr. K.N. Subramanya academic qualifications and awards",
    "Controller of Examinations contact number and office",
    "Autonomous scheme rules for revaluation and makeup exams",
    "Grading system SGPA CGPA calculation VTU autonomous",
    "Fast track semester registration guidelines",
    "Attendance requirement minimum 75 percent shortage condonation",
    "Anti ragging committee contact details and helpline",
    "Student grievance redressal cell portal",
    "Women development cell and internal complaints committee",
    "Rotaract club events and membership recruitment",
    "Ashwa racing formula student team RVCE",
    "Team Chimera hybrid electric vehicle club",
    "Frequency club electronics coding robotics",
    "Raag music club cultural fest 8th Mile",
    "Footprints dance team auditions and achievements",
    "Debate society national parliamentary debate RVCE",
    "IEEE student branch conferences and workshops",
    "ACM student chapter coding competitions hackathons",
    "CSI Computer Society of India student branch",
    "Google Developer Student Club GDSC RVCE",
    "Entrepreneurship development cell EDC E-cell incubation",
    "RVCE center for cognitive computing and AI lab",
    "Center of excellence in quantum computing",
    "Cisco networking academy certification courses",
    "Samsung PRISM research projects for students",
    "Highest package offered in campus placements 2024 2025",
    "Top recruiting companies Microsoft Google Amazon Atlassian",
    "Tier 1 dream companies placement eligibility criteria",
    "Placement registration portal LMPP guidelines",
    "Internship policy sixth semester credits mandatory",
    "Pre placement training soft skills aptitude training",
    "TCS Ninja Digital recruitment drive dates",
    "Infosys HackWithInfy placement opportunity",
    "Wipro Elite National Talent Hunt registration",
    "Capgemini Exceller recruitment process",
    "Accenture ASE and FSE interview questions",
    "Morgan Stanley technology analyst role salary",
    "Goldman Sachs summer internship test syllabus",
    "Oracle campus placement interview experience",
    "Qualcomm hardware engineer recruitment cutoff",
    "Texas Instruments embedded systems placement",
    "Bosch engineering campus recruitment test",
    "Mercedes Benz R&D India hiring details",
    "L&T Technology Services campus interview",
    "Airbus recruitment aerospace engineering",
    "Boeing India innovation center projects",
    "Scholarship schemes for SC ST OBC students SSP portal",
    "National Scholarship Portal NSP post matric",
    "Vidyasiri scholarship eligibility and documents needed",
    "Fee concession for economically weaker sections EWS",
    "Education loan bank facility on campus Canara bank",
    "Hostel mess food menu North Indian South Indian",
    "Boys hostel warden contact room occupancy",
    "Girls hostel security rules curfew timings",
    "Medical health center doctor timings emergency ambulance",
    "Auditorium seating capacity and booking procedure",
    "Gymnasium gym trainer timings boys girls",
    "Cricket ground RVCE tournament matches",
    "Campus Wi-Fi registration IT services RVCE",
    "Alumni association RVCE distinguished alumni list",
    "Annual alumni meet homecoming date",
    "Convocation degree certificate distribution ceremony",
    "RVCE NIRF ranking engineering category rank",
    "NAAC accreditation grade CGPA score",
    "NBA accredited engineering programs Tier 1",
    "RV College of Engineering establishment year 1963",
    "Rashtreeya Sikshana Samithi Trust RSST management",
    "Dean Academics office circular academic calendar",
    "Dean Student Affairs extracurricular activities",
    "Dean R&D sponsored research projects funding",
    "Patent filing assistance intellectual property cell",
    "Technical fest 8th Mile dates schedule events",
    "Kalasurabhi cultural festival competitions",
    "Freshers induction program schedule first year",
    "Orientation day parents students speech principal",
    "RVCE pin code address Mysuru road Bengaluru",
    "Nearest metro station RVCE Mysore Road Purple Line",
    "KSRTC BMTC bus stop outside college gate",
    "Visiting hours for parents and campus tour guidelines",
]

def run_validation():
    print(f"Loading chunks from data/chunks/campus_chunks.jsonl...")
    chunks_path = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
    if not chunks_path.exists():
        print(f"Error: {chunks_path} not found!")
        return

    chunks = list(read_jsonl(chunks_path))
    print(f"Loaded {len(chunks)} chunks.")

    print("\nInitializing Baseline BM25...")
    t0 = time.time()
    base_bm25 = BaselineBM25Retriever(chunks)
    t_base_init = time.time() - t0
    print(f"Baseline initialized in {t_base_init:.2f}s.")

    print("\nInitializing Inverted BM25...")
    t0 = time.time()
    inv_bm25 = InvertedBM25Retriever(chunks)
    t_inv_init = time.time() - t0
    print(f"Inverted initialized in {t_inv_init:.2f}s.")

    print(f"\nBenchmarking {len(QUERY_BANK_100)} representative queries...")

    base_latencies = []
    inv_latencies = []
    exact_matches = 0
    max_score_diff = 0.0
    recall_at_5_matches = 0
    recall_at_10_matches = 0
    recall_at_20_matches = 0

    for idx, q in enumerate(QUERY_BANK_100, 1):
        # Time baseline
        t0 = time.perf_counter()
        r_base = base_bm25.query(q, top_k=20)
        t_base = (time.perf_counter() - t0) * 1000  # ms
        base_latencies.append(t_base)

        # Time inverted
        t0 = time.perf_counter()
        r_inv = inv_bm25.query(q, top_k=20)
        t_inv = (time.perf_counter() - t0) * 1000  # ms
        inv_latencies.append(t_inv)

        # Check ranking and score equivalence
        base_cids = [r["chunk_id"] for r in r_base]
        inv_cids = [r["chunk_id"] for r in r_inv]

        if base_cids == inv_cids:
            exact_matches += 1

        # Check set recall
        if set(base_cids[:5]) == set(inv_cids[:5]):
            recall_at_5_matches += 1
        if set(base_cids[:10]) == set(inv_cids[:10]):
            recall_at_10_matches += 1
        if set(base_cids[:20]) == set(inv_cids[:20]):
            recall_at_20_matches += 1

        # Check score differences
        for rb, ri in zip(r_base, r_inv):
            diff = abs(rb["score"] - ri["score"])
            if diff > max_score_diff:
                max_score_diff = diff

    avg_base_ms = sum(base_latencies) / len(base_latencies)
    avg_inv_ms = sum(inv_latencies) / len(inv_latencies)
    speedup = avg_base_ms / max(0.001, avg_inv_ms)

    report = {
        "total_queries_tested": len(QUERY_BANK_100),
        "exact_ranking_agreement_count": exact_matches,
        "exact_ranking_agreement_pct": (exact_matches / len(QUERY_BANK_100)) * 100,
        "recall_at_5_pct": (recall_at_5_matches / len(QUERY_BANK_100)) * 100,
        "recall_at_10_pct": (recall_at_10_matches / len(QUERY_BANK_100)) * 100,
        "recall_at_20_pct": (recall_at_20_matches / len(QUERY_BANK_100)) * 100,
        "max_score_difference": max_score_diff,
        "avg_baseline_latency_ms": round(avg_base_ms, 2),
        "avg_inverted_latency_ms": round(avg_inv_ms, 2),
        "latency_reduction_pct": round(((avg_base_ms - avg_inv_ms) / avg_base_ms) * 100, 2),
        "speedup_factor": round(speedup, 2),
    }

    print("\n" + "="*50)
    print(" BM25 VALIDATION REPORT (100 QUERIES)")
    print("="*50)
    print(f"Total Queries Tested:            {report['total_queries_tested']}")
    print(f"Exact Top-20 Ranking Agreement:  {report['exact_ranking_agreement_pct']:.2f}% ({exact_matches}/100)")
    print(f"Recall@5 Agreement:              {report['recall_at_5_pct']:.2f}%")
    print(f"Recall@10 Agreement:             {report['recall_at_10_pct']:.2f}%")
    print(f"Recall@20 Agreement:             {report['recall_at_20_pct']:.2f}%")
    print(f"Maximum Score Difference:        {report['max_score_difference']:.10e}")
    print(f"Avg Baseline Latency:            {report['avg_baseline_latency_ms']} ms")
    print(f"Avg Inverted Index Latency:      {report['avg_inverted_latency_ms']} ms")
    print(f"Latency Reduction:               {report['latency_reduction_pct']}% ({report['speedup_factor']}x faster)")
    print("="*50)

    out_file = Path("data/reports/bm25_validation_report.json")
    out_file.write_text(json.dumps(report, indent=2))
    print(f"Saved validation report to {out_file}")

if __name__ == "__main__":
    run_validation()
