"""Unified 40-Question RAG Benchmark Runner with DeepEval & MLflow Integration.

Executes all 40 verified campus questions (`data/benchmark/benchmark_40.csv`)
against the live FastAPI RAG pipeline (`POST /query`), setting
`skip_drift_monitoring=True` and `traffic_type="benchmark"` so benchmark
evaluations never contaminate production River drift baselines.

Outputs:
  - Timestamped archive: `results/benchmark/run_<timestamp>/`
      * `benchmark_results.csv`
      * `benchmark_summary.json`
      * `benchmark_report.md`
  - Top-level latest pointers (never deleting historical run directories):
      * `results/benchmark/benchmark_results.csv`
      * `results/benchmark/benchmark_summary.json`
      * `results/benchmark/benchmark_report.md`
  - MLflow run logged under experiment `RVCE_40Q_Benchmark` with full params,
    metrics, Git commit hash, and CSV/JSON/MD artifacts.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import statistics
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

BENCHMARK_CSV_PATH = Path("data/benchmark/benchmark_40.csv")
BENCHMARK_RESULTS_DIR = Path("results/benchmark")

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "have", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was",
    "were", "will", "with", "this", "these", "those", "their", "its", "can",
    "also", "into", "per", "not", "all", "under", "who", "what", "when", "where",
}


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower().replace("₹", "rs ").replace(",", "")).strip()


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9@._-]+", _normalize_text(text))
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def _token_f1(prediction: str, reference: str) -> float:
    pred_toks = _tokenize(prediction)
    ref_toks = _tokenize(reference)
    if not pred_toks or not ref_toks:
        return 0.0
    common = Counter(pred_toks) & Counter(ref_toks)
    overlap = sum(common.values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred_toks)
    recall = overlap / len(ref_toks)
    return (2 * precision * recall) / (precision + recall)


def _keyword_recall(answer: str, expected_keywords: list[str]) -> tuple[float, list[str], list[str]]:
    if not expected_keywords:
        return 1.0, [], []
    norm_ans = _normalize_text(answer)
    matched: list[str] = []
    missed: list[str] = []
    for kw in expected_keywords:
        norm_kw = _normalize_text(kw)
        if not norm_kw:
            continue
        if norm_kw in norm_ans:
            matched.append(kw)
        else:
            # Also check token-level inclusion for multi-word phrases (e.g., "Rs.100 per day" vs "100 per day")
            kw_toks = _tokenize(kw)
            if kw_toks and all(t in norm_ans for t in kw_toks):
                matched.append(kw)
            else:
                missed.append(kw)
    total = len(matched) + len(missed)
    score = (len(matched) / total) if total > 0 else 0.0
    return score, matched, missed


def _context_grounding_overlap(answer: str, contexts: list[str]) -> float:
    """Measures fraction of answer content tokens grounded in retrieved context chunks."""
    ans_toks = set(_tokenize(answer))
    if not ans_toks or not contexts:
        return 0.0
    ctx_toks = set(_tokenize(" ".join(contexts)))
    if not ctx_toks:
        return 0.0
    return len(ans_toks & ctx_toks) / len(ans_toks)


def _derive_doc_id(chunk_id: str) -> str:
    """Derives parent document_id from chunk_id (e.g. chk_doc_rvcesite_abc_001 -> doc_rvcesite_abc)."""
    cid = chunk_id.strip()
    if cid.startswith("chk_"):
        cid = cid[4:]
    parts = cid.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0]
    return cid


def _get_git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "unknown"


def _http_post_json(
    url: str,
    payload: dict[str, Any],
    timeout: float = 360.0,
    max_429_retries: int = 20,
    retry_wait_seconds: float = 5.0,
    max_timeout_retries: int = 1,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    timeout_attempts = 0
    for attempt in range(max_429_retries + 1):
        req = urllib_request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib_error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code == 429 and attempt < max_429_retries:
                backoff = min(60.0, retry_wait_seconds * (1.5 ** attempt))
                time.sleep(backoff)
                continue
            raise RuntimeError(f"HTTP {exc.code} from {url}: {err_body}") from exc
        except TimeoutError as exc:
            if timeout_attempts < max_timeout_retries:
                timeout_attempts += 1
                time.sleep(5.0)
                continue
            raise RuntimeError(f"Request timeout after {timeout}s to {url}: {exc}") from exc
        except urllib_error.URLError as exc:
            if isinstance(getattr(exc, "reason", None), TimeoutError) and timeout_attempts < max_timeout_retries:
                timeout_attempts += 1
                time.sleep(5.0)
                continue
            raise RuntimeError(f"Connection failed to {url}: {exc}") from exc
    raise RuntimeError(f"Exceeded max HTTP 429 retries for {url}")


def load_benchmark_questions(csv_path: Path = BENCHMARK_CSV_PATH) -> list[dict[str, Any]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Benchmark CSV not found: {csv_path}")
    records: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            row["expected_keywords_list"] = [
                k.strip() for k in (row.get("expected_keywords") or "").split(";") if k.strip()
            ]
            row["source_chunk_ids_list"] = [
                c.strip() for c in (row.get("source_chunk_ids") or "").split(";") if c.strip()
            ]
            records.append(row)
    return records


def _try_deepeval_judge(
    question: str,
    answer: str,
    reference_answer: str,
    retrieval_context: list[str],
) -> dict[str, Any]:
    """Optional DeepEval LLM-as-judge evaluation if OPENAI_API_KEY is configured and enabled."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return {"status": "skipped_no_api_key", "faithfulness": None, "answer_relevancy": None}
    try:
        from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
        from deepeval.test_case import LLMTestCase

        tc = LLMTestCase(
            input=question,
            actual_output=answer,
            expected_output=reference_answer,
            retrieval_context=retrieval_context[:5],
        )
        judge_model = os.getenv("DEEPEVAL_JUDGE_MODEL", "gpt-4o-mini")
        f_metric = FaithfulnessMetric(model=judge_model, threshold=0.7, include_reason=False)
        r_metric = AnswerRelevancyMetric(model=judge_model, threshold=0.7, include_reason=False)
        f_metric.measure(tc)
        r_metric.measure(tc)
        return {
            "status": "completed",
            "faithfulness": round(float(f_metric.score), 4),
            "answer_relevancy": round(float(r_metric.score), 4),
        }
    except Exception as exc:
        return {"status": f"unavailable:{type(exc).__name__}", "faithfulness": None, "answer_relevancy": None}


def _build_benchmark_report_md(summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    relevancy_display = (
        f"{summary['average_answer_relevancy']:.2%}"
        if summary.get("average_answer_relevancy") is not None
        else "unavailable"
    )
    lines = [
        "# RVCE 40-Question Unified RAG Benchmark Report",
        "",
        f"- **Benchmark Run ID:** `{summary['benchmark_run_id']}`",
        f"- **Timestamp (UTC):** `{summary['completed_at_utc']}`",
        f"- **Dataset Version:** `{summary['dataset_version']}`",
        f"- **Git Commit:** `{summary['git_commit']}`",
        f"- **Model / Provider:** `{summary['model']}` (`{summary['provider']}`)",
        f"- **Embedding Model:** `BAAI/bge-small-en-v1.5` (Qdrant `rvce_campus_knowledge` + BM25 + Exact Entity + RRF)",
        f"- **DeepEval Judge Status:** `{summary['deepeval_judge_status']}`",
        f"- **MLflow Run ID:** `{summary.get('mlflow_run_id') or 'not_logged'}`",
        "",
        "## Overall Aggregate Results",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Questions Total | {summary['total_questions']} |",
        f"| Questions Completed | {summary['completed_questions']} |",
        f"| Completion Percentage | {summary.get('completion_percentage', 0.0):.2f}% |",
        f"| Evaluation / Inference Failures | {summary['failed_questions']} |",
        f"| Retrieval Hit Rate (Doc or Chunk) | {summary['retrieval_hit_rate']:.2%} |",
        f"| Exact Chunk Hit Rate | {summary['chunk_hit_rate']:.2%} |",
        f"| Average Keyword Recall | {summary['average_keyword_recall']:.2%} |",
        f"| Average Answer Correctness | {summary['average_correctness']:.2%} |",
        f"| Average Faithfulness / Grounding | {summary['average_faithfulness']:.2%} |",
        f"| Average Answer Relevancy | {relevancy_display} |",
        f"| Grounded Answer Rate (`is_grounded`) | {summary['grounded_answer_rate']:.2%} |",
        f"| Average Citation Precision | {summary['average_citation_precision']:.2%} |",
        f"| Avg Retrieval Latency (s) | {summary['average_retrieval_latency_seconds']:.4f}s |",
        f"| Avg Generation Latency (s) | {summary['average_generation_latency_seconds']:.2f}s |",
        f"| Avg Total End-to-End Latency (s) | {summary['average_total_latency_seconds']:.2f}s |",
        "",
        "## Per-Category Performance",
        "",
        "| Category | Questions | Retrieval Hit Rate | Avg Correctness | Avg Faithfulness | Avg Latency (s) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for cat, stats in sorted(summary.get("per_category", {}).items()):
        lines.append(
            f"| `{cat}` | {stats['count']} | {stats['retrieval_hit_rate']:.2%} | "
            f"{stats['average_correctness']:.2%} | {stats['average_faithfulness']:.2%} | "
            f"{stats['average_total_latency_seconds']:.2f}s |"
        )

    lines.extend(
        [
            "",
            "## Question-Level Traceability Sample (All 40 Questions)",
            "",
            "| ID | Category | Difficulty | Status | Ret Hit | Correctness | Faithfulness | Total (s) |",
            "|---|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for r in rows:
        lines.append(
            f"| `{r['question_id']}` | `{r['category']}` | `{r['difficulty']}` | `{r['status']}` | "
            f"{'YES' if r['retrieval_success'] == 'true' else 'NO'} | "
            f"{float(r['correctness_score']):.2f} | {float(r['faithfulness_score']):.2f} | "
            f"{float(r['total_latency_seconds']):.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _log_to_mlflow(
    summary: dict[str, Any],
    run_dir: Path,
    dataset_path: Path,
    tracking_uri: str | None = None,
) -> str | None:
    try:
        import mlflow

        uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI") or "http://localhost:5000"
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("RVCE_40Q_Benchmark")

        with mlflow.start_run(run_name=summary["benchmark_run_id"]) as run:
            mlflow.log_params(
                {
                    "benchmark_run_id": summary["benchmark_run_id"],
                    "dataset_version": summary["dataset_version"],
                    "dataset_path": str(dataset_path),
                    "total_questions": summary["total_questions"],
                    "llm_model": summary["model"] or "qwen2.5-1.5b-instruct-q4_k_m.gguf",
                    "llm_provider": summary["provider"] or "llama_cpp",
                    "embedding_model": "BAAI/bge-small-en-v1.5",
                    "qdrant_collection": "rvce_campus_knowledge",
                    "retrieval_strategy": "hybrid_dense_bm25_exact_entity_rrf",
                    "top_k": summary["top_k"],
                    "rrf_k": 60,
                    "chunking_strategy": "structure_aware_hierarchical",
                    "git_commit": summary["git_commit"],
                    "deepeval_judge_status": summary["deepeval_judge_status"],
                    "completed_at_utc": summary["completed_at_utc"],
                }
            )

            mlflow.log_metrics(
                {
                    "questions_total": float(summary["total_questions"]),
                    "questions_completed": float(summary["completed_questions"]),
                    "questions_failed": float(summary["failed_questions"]),
                    "retrieval_hit_rate": float(summary["retrieval_hit_rate"]),
                    "chunk_hit_rate": float(summary["chunk_hit_rate"]),
                    "doc_hit_rate": float(summary["doc_hit_rate"]),
                    "average_keyword_recall": float(summary["average_keyword_recall"]),
                    "average_correctness": float(summary["average_correctness"]),
                    "average_faithfulness": float(summary["average_faithfulness"]),
                    "grounded_answer_rate": float(summary["grounded_answer_rate"]),
                    "average_citation_precision": float(summary["average_citation_precision"]),
                    "average_retrieval_latency_seconds": float(summary["average_retrieval_latency_seconds"]),
                    "average_generation_latency_seconds": float(summary["average_generation_latency_seconds"]),
                    "average_total_latency_seconds": float(summary["average_total_latency_seconds"]),
                }
            )

            for cat, stats in summary.get("per_category", {}).items():
                mlflow.log_metric(f"cat_correctness_{cat}", float(stats["average_correctness"]))
                mlflow.log_metric(f"cat_retrieval_hit_{cat}", float(stats["retrieval_hit_rate"]))

            for art in (
                run_dir / "benchmark_results.csv",
                run_dir / "benchmark_summary.json",
                run_dir / "benchmark_report.md",
                dataset_path,
            ):
                if art.exists():
                    mlflow.log_artifact(str(art))

            return run.info.run_id
    except Exception as exc:
        print(f"[WARN] MLflow logging skipped/failed: {exc}")
        return None


def run_benchmark(
    api_url: str = "http://127.0.0.1:8000",
    dataset_path: Path = BENCHMARK_CSV_PATH,
    results_dir: Path = BENCHMARK_RESULTS_DIR,
    top_k: int = 3,
    limit: int | None = None,
    timeout: float = 360.0,
    enable_deepeval_judge: bool = False,
    log_mlflow: bool = True,
    mlflow_tracking_uri: str | None = None,
    git_commit_override: str | None = None,
    resume_from: Path | None = None,
) -> dict[str, Any]:
    """Runs the 40-question RAG benchmark through live FastAPI POST /query."""
    questions = load_benchmark_questions(dataset_path)
    if limit is not None and limit > 0:
        questions = questions[:limit]

    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    run_id = f"run_{ts_slug}"
    run_dir = results_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    git_commit = (git_commit_override or "").strip() or _get_git_commit()
    dataset_version = questions[0].get("dataset_version", "1.0.0") if questions else "1.0.0"

    resumed_by_qid: dict[str, dict[str, Any]] = {}
    if resume_from and Path(resume_from).exists():
        with Path(resume_from).open("r", encoding="utf-8", newline="") as fh:
            for prev in csv.DictReader(fh):
                if prev.get("status") == "completed" and (prev.get("generated_answer") or "").strip():
                    resumed_by_qid[prev["question_id"]] = dict(prev)
        print(
            f"[RESUME] Loaded {len(resumed_by_qid)} valid completed rows from {resume_from}",
            flush=True,
        )

    csv_fields = [
        "benchmark_run_id",
        "dataset_version",
        "question_id",
        "category",
        "difficulty",
        "answer_type",
        "status",
        "retrieval_success",
        "chunk_hit",
        "doc_hit",
        "retrieved_chunk_count",
        "keyword_recall",
        "token_f1",
        "correctness_score",
        "faithfulness_score",
        "answer_relevancy",
        "faithfulness_method",
        "deepeval_judge_status",
        "is_grounded",
        "citation_precision",
        "retrieval_latency_seconds",
        "generation_latency_seconds",
        "total_latency_seconds",
        "expected_chunk_ids",
        "retrieved_chunk_ids",
        "matched_keywords",
        "missed_keywords",
        "reference_answer",
        "generated_answer",
        "error_message",
    ]

    run_csv_path = run_dir / "benchmark_results.csv"
    with run_csv_path.open("w", encoding="utf-8", newline="") as fh:
        csv.DictWriter(fh, fieldnames=csv_fields).writeheader()

    result_rows: list[dict[str, Any]] = []
    model_name = ""
    provider_name = ""
    judge_status_summary = "disabled_deterministic_mode" if not enable_deepeval_judge else "enabled"

    def _compute_and_write_summary(is_final: bool = False) -> dict[str, Any]:
        completed = [r for r in result_rows if r["status"] == "completed"]
        failed = [r for r in result_rows if r["status"] != "completed"]

        def _mean(key: str, subset: list[dict[str, Any]]) -> float:
            vals = [float(x[key]) for x in subset if x.get(key) not in ("", None)]
            return round(statistics.fmean(vals), 4) if vals else 0.0

        ret_hits = sum(1 for r in completed if r["retrieval_success"] == "true")
        chk_hits = sum(1 for r in completed if r["chunk_hit"] == "true")
        doc_hits = sum(1 for r in completed if r["doc_hit"] == "true")
        grounded = sum(1 for r in completed if r["is_grounded"] == "true")
        n_comp = len(completed)

        per_cat: dict[str, Any] = {}
        cats = sorted({r["category"] for r in result_rows})
        for cat in cats:
            c_rows = [r for r in completed if r["category"] == cat]
            c_total = sum(1 for r in result_rows if r["category"] == cat)
            c_hits = sum(1 for r in c_rows if r["retrieval_success"] == "true")
            per_cat[cat] = {
                "count": c_total,
                "completed": len(c_rows),
                "retrieval_hit_rate": round(c_hits / len(c_rows), 4) if c_rows else 0.0,
                "average_correctness": _mean("correctness_score", c_rows),
                "average_faithfulness": _mean("faithfulness_score", c_rows),
                "average_total_latency_seconds": _mean("total_latency_seconds", c_rows),
            }

        relevancy_vals = [
            float(x["answer_relevancy"])
            for x in completed
            if x.get("answer_relevancy") not in ("", None, "unavailable")
        ]
        avg_relevancy = round(statistics.fmean(relevancy_vals), 4) if relevancy_vals else None

        now_dt = datetime.now(timezone.utc)
        summary_obj = {
            "benchmark_run_id": run_id,
            "dataset_version": dataset_version,
            "git_commit": git_commit,
            "api_url": api_url,
            "top_k": top_k,
            "model": model_name or "qwen2.5-1.5b-instruct-q4_k_m.gguf",
            "provider": provider_name or "llama_cpp",
            "status": "completed" if is_final else "in_progress",
            "completed_at_utc": now_dt.isoformat(),
            "completed_timestamp_unix": round(now_dt.timestamp(), 2),
            "deepeval_judge_status": judge_status_summary,
            "total_questions": len(questions),
            "completed_questions": n_comp,
            "failed_questions": len(failed),
            "completion_percentage": round((n_comp / len(questions)) * 100.0, 2) if questions else 0.0,
            "retrieval_hit_rate": round(ret_hits / n_comp, 4) if n_comp else 0.0,
            "chunk_hit_rate": round(chk_hits / n_comp, 4) if n_comp else 0.0,
            "doc_hit_rate": round(doc_hits / n_comp, 4) if n_comp else 0.0,
            "average_keyword_recall": _mean("keyword_recall", completed),
            "average_correctness": _mean("correctness_score", completed),
            "average_faithfulness": _mean("faithfulness_score", completed),
            "average_answer_relevancy": avg_relevancy,
            "grounded_answer_rate": round(grounded / n_comp, 4) if n_comp else 0.0,
            "average_citation_precision": _mean("citation_precision", completed),
            "average_retrieval_latency_seconds": _mean("retrieval_latency_seconds", completed),
            "average_generation_latency_seconds": _mean("generation_latency_seconds", completed),
            "average_total_latency_seconds": _mean("total_latency_seconds", completed),
            "per_category": per_cat,
            "mlflow_run_id": None,
        }
        # Persist incremental summary so Prometheus/Grafana sees real progress!
        with (run_dir / "benchmark_summary.json").open("w", encoding="utf-8") as fh:
            json.dump(summary_obj, fh, indent=2)
        with (results_dir / "benchmark_summary.json").open("w", encoding="utf-8") as fh:
            json.dump(summary_obj, fh, indent=2)
        return summary_obj

    for idx, q in enumerate(questions, start=1):
        qid = q["question_id"]
        expected_chunks = set(q["source_chunk_ids_list"])
        expected_docs = {_derive_doc_id(c) for c in expected_chunks}

        if qid in resumed_by_qid:
            prev_row = resumed_by_qid[qid]
            row_out = {k: prev_row.get(k, "") for k in csv_fields}
            row_out["benchmark_run_id"] = run_id
            row_out["dataset_version"] = dataset_version
            if not row_out.get("answer_relevancy"):
                row_out["answer_relevancy"] = "unavailable"
            if not row_out.get("reference_answer"):
                row_out["reference_answer"] = (q.get("reference_answer") or "").replace("\n", " ")
            result_rows.append(row_out)
            with run_csv_path.open("a", encoding="utf-8", newline="") as fh:
                csv.DictWriter(fh, fieldnames=csv_fields).writerow(row_out)
            shutil.copy2(run_csv_path, results_dir / "benchmark_results.csv")
            _compute_and_write_summary(is_final=False)
            print(
                f"[{idx:02d}/{len(questions):02d}] {qid} ({q['category']}) | RESUMED | "
                f"ret={'HIT' if row_out['retrieval_success'] == 'true' else 'MISS'} | "
                f"corr={float(row_out['correctness_score']):.2f} | "
                f"faith={float(row_out['faithfulness_score']):.2f} | "
                f"lat={float(row_out['total_latency_seconds']):.1f}s",
                flush=True,
            )
            continue

        row_out: dict[str, Any] = {
            "benchmark_run_id": run_id,
            "dataset_version": dataset_version,
            "question_id": qid,
            "category": q["category"],
            "difficulty": q["difficulty"],
            "answer_type": q["answer_type"],
            "status": "failed",
            "retrieval_success": "false",
            "chunk_hit": "false",
            "doc_hit": "false",
            "retrieved_chunk_count": 0,
            "keyword_recall": 0.0,
            "token_f1": 0.0,
            "correctness_score": 0.0,
            "faithfulness_score": 0.0,
            "answer_relevancy": "unavailable",
            "faithfulness_method": "unavailable",
            "deepeval_judge_status": "skipped",
            "is_grounded": "false",
            "citation_precision": 0.0,
            "retrieval_latency_seconds": 0.0,
            "generation_latency_seconds": 0.0,
            "total_latency_seconds": 0.0,
            "expected_chunk_ids": "; ".join(q["source_chunk_ids_list"]),
            "retrieved_chunk_ids": "",
            "matched_keywords": "",
            "missed_keywords": "",
            "reference_answer": (q.get("reference_answer") or "").replace("\n", " "),
            "generated_answer": "",
            "error_message": "",
        }

        t_req = time.time()
        try:
            resp = _http_post_json(
                f"{api_url.rstrip('/')}/query",
                {
                    "query": q["question"],
                    "top_k": top_k,
                    "include_context": True,
                    "skip_drift_monitoring": True,
                    "traffic_type": "benchmark",
                    "benchmark_run_id": run_id,
                    "is_synthetic": False,
                    "dataset_version": dataset_version,
                },
                timeout=timeout,
            )
            total_lat = float(resp.get("latency_seconds", time.time() - t_req))
            ret_lat = float(resp.get("retrieval_latency_seconds", 0.0))
            gen_lat = float(resp.get("generation_latency_seconds", max(0.0, total_lat - ret_lat)))

            answer = (resp.get("answer") or "").strip()
            ret_chunk_ids = resp.get("retrieved_chunk_ids") or []
            ret_doc_ids = resp.get("retrieved_doc_ids") or []
            ret_contexts = resp.get("retrieval_context") or []
            is_grounded = bool(resp.get("is_grounded", False))
            cit_prec = resp.get("citation_precision")
            cit_prec_val = float(cit_prec) if cit_prec is not None else 0.0

            if not model_name and resp.get("model"):
                model_name = str(resp["model"])
            if not provider_name and resp.get("provider"):
                provider_name = str(resp["provider"])

            chunk_hit = bool(expected_chunks & set(ret_chunk_ids))
            doc_hit = bool(expected_docs & set(ret_doc_ids))
            ret_success = (chunk_hit or doc_hit) and int(resp.get("retrieved_chunk_count", 0)) > 0

            kw_rec, matched_kw, missed_kw = _keyword_recall(answer, q["expected_keywords_list"])
            tf1 = _token_f1(answer, q["reference_answer"])
            correctness = round(min(1.0, 0.70 * kw_rec + 0.30 * tf1), 4)

            ctx_overlap = _context_grounding_overlap(answer, ret_contexts)
            ans_relevancy: Any = "unavailable"
            if enable_deepeval_judge:
                judge_res = _try_deepeval_judge(
                    q["question"], answer, q["reference_answer"], ret_contexts
                )
                row_out["deepeval_judge_status"] = judge_res["status"]
                judge_status_summary = judge_res["status"]
                if judge_res.get("answer_relevancy") is not None:
                    ans_relevancy = judge_res["answer_relevancy"]
                if judge_res["faithfulness"] is not None:
                    faithfulness = judge_res["faithfulness"]
                    faith_method = "deepeval_llm_judge"
                else:
                    faithfulness = round(
                        (0.6 * cit_prec_val + 0.4 * ctx_overlap) if cit_prec is not None else ctx_overlap,
                        4,
                    )
                    faith_method = "grounded_citation_and_context_overlap"
            else:
                row_out["deepeval_judge_status"] = "disabled_deterministic_mode"
                faithfulness = round(
                    (0.6 * cit_prec_val + 0.4 * ctx_overlap) if cit_prec is not None else ctx_overlap,
                    4,
                )
                faith_method = "grounded_citation_and_context_overlap"

            row_out.update(
                {
                    "status": "completed",
                    "retrieval_success": "true" if ret_success else "false",
                    "chunk_hit": "true" if chunk_hit else "false",
                    "doc_hit": "true" if doc_hit else "false",
                    "retrieved_chunk_count": int(resp.get("retrieved_chunk_count", 0)),
                    "keyword_recall": round(kw_rec, 4),
                    "token_f1": round(tf1, 4),
                    "correctness_score": correctness,
                    "faithfulness_score": faithfulness,
                    "answer_relevancy": ans_relevancy,
                    "faithfulness_method": faith_method,
                    "is_grounded": "true" if is_grounded else "false",
                    "citation_precision": round(cit_prec_val, 4),
                    "retrieval_latency_seconds": round(ret_lat, 4),
                    "generation_latency_seconds": round(gen_lat, 4),
                    "total_latency_seconds": round(total_lat, 3),
                    "retrieved_chunk_ids": "; ".join(ret_chunk_ids),
                    "matched_keywords": "; ".join(matched_kw),
                    "missed_keywords": "; ".join(missed_kw),
                    "generated_answer": answer.replace("\n", " "),
                    "error_message": "",
                }
            )
            print(
                f"[{idx:02d}/{len(questions):02d}] {qid} ({q['category']}) | "
                f"ret={'HIT' if ret_success else 'MISS'} | corr={correctness:.2f} | "
                f"faith={faithfulness:.2f} | lat={total_lat:.1f}s",
                flush=True,
            )
        except Exception as exc:
            row_out["error_message"] = str(exc)[:300]
            print(f"[{idx:02d}/{len(questions):02d}] {qid} FAILED: {exc}", flush=True)

        result_rows.append(row_out)
        with run_csv_path.open("a", encoding="utf-8", newline="") as fh:
            csv.DictWriter(fh, fieldnames=csv_fields).writerow(row_out)
        shutil.copy2(run_csv_path, results_dir / "benchmark_results.csv")

        _compute_and_write_summary(is_final=False)

    final_summary = _compute_and_write_summary(is_final=True)
    report_md = _build_benchmark_report_md(final_summary, result_rows)
    (run_dir / "benchmark_report.md").write_text(report_md, encoding="utf-8")

    # Log to MLflow if enabled
    if log_mlflow:
        mlflow_run_id = _log_to_mlflow(
            summary=final_summary,
            run_dir=run_dir,
            dataset_path=dataset_path,
            tracking_uri=mlflow_tracking_uri,
        )
        if mlflow_run_id:
            final_summary["mlflow_run_id"] = mlflow_run_id
            with (run_dir / "benchmark_summary.json").open("w", encoding="utf-8") as fh:
                json.dump(final_summary, fh, indent=2)
            report_md = _build_benchmark_report_md(final_summary, result_rows)
            (run_dir / "benchmark_report.md").write_text(report_md, encoding="utf-8")

    # Update top-level latest files (preserving all historical run_* folders)
    shutil.copy2(run_csv_path, results_dir / "benchmark_results.csv")
    shutil.copy2(run_dir / "benchmark_summary.json", results_dir / "benchmark_summary.json")
    shutil.copy2(run_dir / "benchmark_report.md", results_dir / "benchmark_report.md")

    return final_summary
