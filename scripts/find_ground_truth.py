"""Finds exact ground truth chunk IDs for standardized evaluation queries."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.common import read_jsonl

chunks_path = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
queries = [
    {
        "id": "q1_principal",
        "query": "Who is the principal of RVCE?",
        "keywords": ["subramanya", "principal"],
    },
    {
        "id": "q2_placements",
        "query": "What are the placement statistics in RVCE?",
        "keywords": ["placement", "offers", "highest"],
    },
    {
        "id": "q3_aiml_faculty",
        "query": "List the associate professors of AIML",
        "keywords": ["artificial intelligence", "machine learning", "associate professor"],
    },
    {
        "id": "q4_admission_criteria",
        "query": "What are the eligibility criteria for B.E. admission?",
        "keywords": ["eligibility", "admission", "marks", "physics", "mathematics"],
    },
    {
        "id": "q5_fee_circular",
        "query": "Fee payment extension circular for higher semester",
        "keywords": ["circular", "extension", "fee", "higher semester"],
    },
]

print("Searching campus chunks for ground truth evidence...")
ground_truth = {}
for q in queries:
    matched_chunks = []
    for item in read_jsonl(chunks_path):
        txt = (item.get("content") or item.get("text") or "").lower()
        title = (item.get("title") or "").lower()
        full = f"{title} {txt}"
        
        # Check if all keywords are present
        if all(kw in full for kw in q["keywords"]):
            matched_chunks.append({
                "chunk_id": item["chunk_id"],
                "title": item.get("title", ""),
                "source_type": item.get("source_type", ""),
                "snippet": txt[:120].replace("\n", " "),
            })
            if len(matched_chunks) >= 3:
                break
    ground_truth[q["id"]] = {
        "query": q["query"],
        "keywords": q["keywords"],
        "expected_chunk_ids": [c["chunk_id"] for c in matched_chunks],
        "matches": matched_chunks,
    }
    print(f"\nQuery: {q['query']}")
    print(f"Matched {len(matched_chunks)} chunks: {[c['chunk_id'] for c in matched_chunks]}")
    for m in matched_chunks:
        print(f"  - [{m['chunk_id']}] ({m['source_type']}) {m['title']}: {m['snippet']}...")

import json
out_file = ROOT / "data" / "evaluation" / "mlflow" / "retrieval_ground_truth.json"
out_file.parent.mkdir(parents=True, exist_ok=True)
with open(out_file, "w", encoding="utf-8") as f:
    json.dump(ground_truth, f, indent=2)
print(f"\nSaved ground truth to {out_file}")
