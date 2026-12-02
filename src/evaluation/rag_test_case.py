"""
DeepEval LLMTestCase converter and builder for RVCE Campus Information Assistant.
Maps RAG API responses, retrieved contexts, citations, and ground-truth answers into DeepEval test cases.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

from deepeval.test_case import LLMTestCase

logger = logging.getLogger("rag_test_case")


def create_rag_test_case(
    query: str,
    actual_output: str,
    retrieval_context: Optional[List[str]] = None,
    expected_output: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
) -> LLMTestCase:
    """
    Construct a validated DeepEval LLMTestCase from RAG components.

    Args:
        query: The user question.
        actual_output: The generated LLM answer.
        retrieval_context: List of retrieved text chunks used to answer the question.
        expected_output: Optional ground-truth answer for precision and recall metrics.
        metadata: Additional diagnostic metadata (citations, source IDs, latency, etc.).
        name: Optional label or ID for the test case.

    Returns:
        LLMTestCase configured for DeepEval evaluation.
    """
    clean_query = (query or "").strip()
    if not clean_query:
        clean_query = "RVCE Campus Information Query"

    clean_output = (actual_output or "").strip()
    if not clean_output:
        clean_output = "No answer generated."

    clean_contexts = []
    if retrieval_context:
        for c in retrieval_context:
            if isinstance(c, str) and c.strip():
                clean_contexts.append(c.strip())
            elif isinstance(c, dict):
                body = (c.get("content") or c.get("text") or "").strip()
                if body:
                    clean_contexts.append(body)

    # DeepEval requires at least an empty list if None
    ctx_list = clean_contexts if clean_contexts else ["No retrieval context available."]

    clean_expected = (expected_output or "").strip() or None

    meta = metadata.copy() if metadata else {}
    if name:
        meta["test_name"] = name

    return LLMTestCase(
        input=clean_query,
        actual_output=clean_output,
        retrieval_context=ctx_list,
        expected_output=clean_expected,
        metadata=meta,
    )


def test_case_from_response(
    query: str,
    response_data: Union[Dict[str, Any], Any],
    expected_output: Optional[str] = None,
    retrieval_context: Optional[List[str]] = None,
    additional_metadata: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
) -> LLMTestCase:
    """
    Construct an LLMTestCase directly from a FastAPI QueryResponse object or dict.

    Args:
        query: Query string.
        response_data: QueryResponse model or dictionary returned by /query.
        expected_output: Optional ground-truth reference answer.
        retrieval_context: Optional explicit retrieval context if not embedded in response_data.
        additional_metadata: Optional extra metadata dictionary.
        name: Optional test case identifier.

    Returns:
        LLMTestCase ready for metric execution.
    """
    if hasattr(response_data, "dict"):
        data = response_data.dict()
    elif hasattr(response_data, "model_dump"):
        data = response_data.model_dump()
    elif isinstance(response_data, dict):
        data = response_data
    else:
        data = {"answer": str(response_data)}

    actual_answer = data.get("answer", "")

    # Retrieve context from response if available, or fallback to passed parameter
    contexts = retrieval_context or data.get("retrieval_context", [])

    trace_id = data.get("trace_id") or data.get("langsmith_trace_id")
    meta = {
        "is_grounded": data.get("is_grounded", False),
        "citation_precision": data.get("citation_precision"),
        "citations": data.get("citations", []),
        "verified_citations": data.get("verified_citations", []),
        "unverified_citations": data.get("unverified_citations", []),
        "retrieved_chunk_count": data.get("retrieved_chunk_count", len(contexts)),
        "retrieved_doc_ids": data.get("retrieved_doc_ids", []),
        "model": data.get("model", ""),
        "provider": data.get("provider", ""),
        "latency_seconds": data.get("latency_seconds", 0.0),
        "langsmith_trace_id": trace_id,
    }

    if additional_metadata:
        meta.update(additional_metadata)

    return create_rag_test_case(
        query=query or data.get("query", ""),
        actual_output=actual_answer,
        retrieval_context=contexts,
        expected_output=expected_output,
        metadata=meta,
        name=name,
    )


# Prevent pytest from treating helper function as a test
test_case_from_response.__test__ = False
