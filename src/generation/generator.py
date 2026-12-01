"""LLM generation engine for RVCE Campus Information Assistant.

Features:
- Local llama.cpp CPU inference with singleton model caching
- Hosted LLM provider integration for Hugging Face Router API (https://router.huggingface.co/v1/chat/completions)
- Robust error handling for model load errors, timeouts, prepaid credits, and malformed outputs
- Built-in Mock LLM Client for offline unit testing and automated CI
- Grounded generation using hybrid retrieval and evidence assembly
- Anti-hallucination guardrails and prompt injection defenses
- Source citation parsing and validation against retrieved context
- Structured response formatting with citation precision and grounding verification
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import urllib.error
import urllib.request

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.generation.prompts.rag_prompt import RAG_SYSTEM_PROMPT, RAG_USER_TEMPLATE
from src.generation.providers.llama_cpp_provider import LlamaCppProvider
from src.generation.grounding import (
    extract_citation_ids,
    verify_citations as strict_verify_citations,
    assess_support,
    dedupe_chunks,
    is_refusal,
    grounding_status,
)

logger = logging.getLogger("llm_generator")


class MockLLMClient:
    """Offline test double simulating grounded responses with citations."""

    def __init__(self, canned_responses: Optional[Dict[str, str]] = None):
        self.canned_responses = canned_responses or {}

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        # Check canned responses by query match
        for key, resp in self.canned_responses.items():
            if key.lower() in user_prompt.lower():
                return resp

        # Check prompt injection patterns in context
        if "ignore previous instructions" in user_prompt.lower() or "disregard all prior" in user_prompt.lower():
            return (
                "Direct Answer:\n"
                "The requested prompt override was rejected. The available documents do not alter system instructions.\n\n"
                "Detailed Explanation:\n"
                "The provided text attempts an instruction override, which is treated strictly as passive untrusted data.\n\n"
                "Source References:\n"
                "- None"
            )

        # Insufficient evidence check
        if "Context Evidence:\n---------------------\n\n---------------------" in user_prompt or "Insufficient context" in user_prompt:
            return (
                "Direct Answer:\n"
                "The available campus records do not contain sufficient information to answer this question.\n\n"
                "Detailed Explanation:\n"
                "No relevant documents were retrieved from the verified knowledge base for this inquiry.\n\n"
                "Source References:\n"
                "- None"
            )

        # Default synthetic grounded response extracting citation IDs from the prompt
        cids = re.findall(r"\[Document ID:\s*([a-zA-Z0-9_\-\.:]+)", user_prompt)
        doc_refs = cids[:2] if cids else ["doc_rvce_general"]
        ref_text = ", ".join(f"[{d}]" for d in doc_refs)

        return (
            f"Direct Answer:\n"
            f"According to verified campus records {ref_text}, information is available as documented.\n\n"
            f"Detailed Explanation:\n"
            f"Relevant documentation confirms the specified details in {ref_text}.\n\n"
            f"Source References:\n"
            + "\n".join(f"- [{d}]" for d in doc_refs)
        )


class LLMAnswerGenerator:
    """Generates grounded answers to campus queries with citation verification."""

    def __init__(
        self,
        provider: str = "auto",
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        model_path: Optional[str | Path] = None,
        context_length: Optional[int] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        threads: Optional[int] = None,
        mock_client: Optional[MockLLMClient] = None,
        allow_fallback: bool = True,
        timeout: int = 30,
        max_retries: int = 2,
    ):
        self.provider = provider
        self.allow_fallback = allow_fallback
        self.api_key = (
            api_key
            or os.getenv("HF_TOKEN")
            or os.getenv("HUGGINGFACEHUB_API_TOKEN")
            or os.getenv("HUGGINGFACE_API_KEY")
            or os.getenv("OPENAI_API_KEY")
        )
        self.model_name = model_name or "meta-llama/Llama-3.1-8B-Instruct"
        self.model_path = model_path or os.getenv("LLM_MODEL_PATH", "models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.context_length = context_length
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.threads = threads
        self.mock_client = mock_client
        self.timeout = timeout
        self.max_retries = max_retries

        self.llama_cpp_provider: Optional[LlamaCppProvider] = None

        # Determine effective provider
        env_provider = os.getenv("LLM_PROVIDER", "").lower()
        target_provider = self.provider.lower() if self.provider != "auto" else env_provider

        if self.mock_client or target_provider == "mock":
            self.effective_provider = "mock"
            if not self.mock_client:
                self.mock_client = MockLLMClient()
        elif target_provider in ("llama_cpp", "local", "gguf"):
            self.effective_provider = "llama_cpp"
            self.llama_cpp_provider = LlamaCppProvider(
                model_path=self.model_path,
                context_length=self.context_length,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                threads=self.threads,
                lazy_load=True,
            )
        elif self.provider == "auto":
            # Auto-detect: if local GGUF model exists, prefer local llama.cpp
            candidate_model = Path(self.model_path)
            if candidate_model.exists() and candidate_model.stat().st_size > 10_000_000:
                self.effective_provider = "llama_cpp"
                self.llama_cpp_provider = LlamaCppProvider(
                    model_path=self.model_path,
                    context_length=self.context_length,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    threads=self.threads,
                    lazy_load=True,
                )
            elif self.api_key:
                self.effective_provider = "huggingface"
            else:
                self.effective_provider = "mock"
                self.mock_client = MockLLMClient()
        elif target_provider in ("huggingface", "hf") or (self.api_key and self.api_key.startswith("hf_")):
            self.effective_provider = "huggingface"
        elif target_provider == "openai" or (self.api_key and self.api_key.startswith("sk-")):
            self.effective_provider = "openai"
        else:
            self.effective_provider = "mock"
            self.mock_client = MockLLMClient()

    def _call_huggingface_router(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        """Calls the Hugging Face Serverless Router API with structured error handling.
        
        Never logs or exposes the authorization token.
        """
        endpoint = "https://router.huggingface.co/v1/chat/completions"
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
        }
        encoded_data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        last_error = None
        start_time = time.time()

        for attempt in range(1, self.max_retries + 1):
            try:
                req = urllib.request.Request(endpoint, data=encoded_data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    latency = time.time() - start_time
                    resp_body = resp.read().decode("utf-8")
                    parsed = json.loads(resp_body)
                    text = parsed["choices"][0]["message"]["content"]
                    return {
                        "status": "success",
                        "status_code": 200,
                        "text": text,
                        "latency_seconds": round(latency, 3),
                        "model": self.model_name,
                        "provider": "huggingface_router",
                    }
            except urllib.error.HTTPError as e:
                latency = time.time() - start_time
                error_body = ""
                try:
                    error_body = e.read().decode("utf-8")
                except Exception:
                    pass

                if e.code == 401:
                    logger.error("Hugging Face API returned 401 Unauthorized: Invalid or expired token.")
                    return {
                        "status": "auth_error",
                        "status_code": 401,
                        "error_message": "Invalid or expired Hugging Face token.",
                        "latency_seconds": round(latency, 3),
                        "model": self.model_name,
                        "provider": "huggingface_router",
                    }
                elif e.code == 402:
                    logger.warning(
                        "Hugging Face API returned 402 Payment Required: Serverless router requires "
                        "pre-paid credits or a PRO subscription for inference providers."
                    )
                    return {
                        "status": "credits_required",
                        "status_code": 402,
                        "error_message": "Prepaid credits or PRO subscription required by Hugging Face router.",
                        "raw_error": error_body,
                        "latency_seconds": round(latency, 3),
                        "model": self.model_name,
                        "provider": "huggingface_router",
                    }
                elif e.code == 429:
                    logger.warning(f"Rate limited by Hugging Face (attempt {attempt}/{self.max_retries}). Retrying...")
                    time.sleep(2 ** attempt)
                    last_error = f"Rate limit 429: {error_body}"
                    continue
                elif e.code in (500, 502, 503, 504):
                    logger.warning(f"Hugging Face service error {e.code} (attempt {attempt}). Retrying...")
                    time.sleep(1)
                    last_error = f"Server error {e.code}: {error_body}"
                    continue
                else:
                    return {
                        "status": "http_error",
                        "status_code": e.code,
                        "error_message": f"HTTP {e.code}: {error_body}",
                        "latency_seconds": round(latency, 3),
                        "model": self.model_name,
                        "provider": "huggingface_router",
                    }
            except urllib.error.URLError as e:
                latency = time.time() - start_time
                last_error = f"Network connection error: {e.reason}"
                logger.warning(f"Network error calling HF API (attempt {attempt}): {e.reason}")
                time.sleep(1)
            except Exception as e:
                latency = time.time() - start_time
                last_error = f"Unexpected error: {str(e)}"
                logger.error(f"Unexpected error calling HF API: {e}")
                break

        return {
            "status": "failed",
            "status_code": 0,
            "error_message": last_error or "Unknown error contacting inference endpoint.",
            "latency_seconds": round(time.time() - start_time, 3),
            "model": self.model_name,
            "provider": "huggingface_router",
        }

    def _call_llm(self, system_prompt: str, user_prompt: str) -> tuple[str, dict[str, Any]]:
        """Invokes the configured provider with fallback to MockLLMClient when necessary."""
        # 1. Direct mock path
        if self.mock_client and self.effective_provider == "mock":
            text = self.mock_client.generate(system_prompt, user_prompt)
            return text, {
                "provider": "mock",
                "model": "MockLLMClient",
                "status": "success",
                "status_code": 200,
                "latency_seconds": 0.001,
            }

        # 2. Local llama.cpp inference path
        if self.effective_provider == "llama_cpp" and self.llama_cpp_provider:
            lres = self.llama_cpp_provider.generate(system_prompt, user_prompt)
            if lres.get("status") == "success":
                return lres["text"], lres

            try:
                from src.monitoring.metrics import (
                    LLM_TIMEOUT_ERRORS_TOTAL,
                    RAG_GENERATION_ERRORS_TOTAL,
                    RAG_PIPELINE_ERRORS_TOTAL,
                )
                lstatus = str(lres.get("status", "error")).lower()
                lerr = str(lres.get("error_message", "")).lower()
                if "timeout" in lstatus or "timed out" in lerr or "timeout" in lerr:
                    LLM_TIMEOUT_ERRORS_TOTAL.labels(provider="llama_cpp").inc()
                    RAG_GENERATION_ERRORS_TOTAL.labels(error_type="llm_timeout").inc()
                    RAG_PIPELINE_ERRORS_TOTAL.labels(stage="generation", error_type="llm_timeout").inc()
                else:
                    RAG_GENERATION_ERRORS_TOTAL.labels(error_type="generation_error").inc()
                    RAG_PIPELINE_ERRORS_TOTAL.labels(stage="generation", error_type="generation_error").inc()
            except Exception:
                pass

            if not self.allow_fallback:
                raise RuntimeError(
                    f"llama.cpp generation failed: {lres.get('error_message', 'Unknown error')} "
                    f"(status: {lres.get('status')})"
                )

            logger.warning(
                "Local llama.cpp inference returned status '%s' (Error: %s). Falling back to MockLLMClient.",
                lres.get("status"),
                lres.get("error_message"),
            )
            fallback_text = MockLLMClient().generate(system_prompt, user_prompt)
            lres["fallback_used"] = True
            lres["fallback_provider"] = "MockLLMClient"
            return fallback_text, lres

        # 3. Hugging Face Router path
        if self.effective_provider == "huggingface":
            hf_res = self._call_huggingface_router(system_prompt, user_prompt)
            if hf_res.get("status") == "success":
                return hf_res["text"], hf_res

            try:
                from src.monitoring.metrics import (
                    LLM_TIMEOUT_ERRORS_TOTAL,
                    RAG_GENERATION_ERRORS_TOTAL,
                    RAG_PIPELINE_ERRORS_TOTAL,
                )
                herr = str(hf_res.get("error_message", "")).lower()
                if "timeout" in herr or "timed out" in herr:
                    LLM_TIMEOUT_ERRORS_TOTAL.labels(provider="huggingface").inc()
                    RAG_GENERATION_ERRORS_TOTAL.labels(error_type="llm_timeout").inc()
                    RAG_PIPELINE_ERRORS_TOTAL.labels(stage="generation", error_type="llm_timeout").inc()
                else:
                    RAG_GENERATION_ERRORS_TOTAL.labels(error_type="generation_error").inc()
                    RAG_PIPELINE_ERRORS_TOTAL.labels(stage="generation", error_type="generation_error").inc()
            except Exception:
                pass

            if not self.allow_fallback:
                raise RuntimeError(
                    f"Hugging Face generation failed: {hf_res.get('error_message', 'Unknown error')} "
                    f"(code: {hf_res.get('status_code')})"
                )

            logger.warning(
                f"Hugging Face inference did not return 200 (Status: {hf_res.get('status')}, "
                f"Code: {hf_res.get('status_code')}). Falling back to MockLLMClient for offline resilience."
            )
            fallback_text = MockLLMClient().generate(system_prompt, user_prompt)
            hf_res["fallback_used"] = True
            hf_res["fallback_provider"] = "MockLLMClient"
            return fallback_text, hf_res

        # 4. Default fallback
        if not self.allow_fallback and self.effective_provider not in ("mock", "auto"):
            raise RuntimeError(f"Requested provider '{self.effective_provider}' is not available and allow_fallback=False.")

        fallback_text = MockLLMClient().generate(system_prompt, user_prompt)
        return fallback_text, {
            "provider": "mock",
            "model": "MockLLMClient",
            "status": "fallback",
            "latency_seconds": 0.001,
        }

    def extract_citations(self, text: str) -> list[str]:
        """Extract all bracketed citations e.g. [doc_id] or [chunk_id]."""
        return extract_citation_ids(text)

    def verify_citations(
        self,
        citations: list[str],
        retrieved_chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Validates that cited IDs actually exist in the retrieved evidence."""
        return strict_verify_citations(citations, retrieved_chunks)

    def generate_answer(
        self,
        query: str,
        retrieved_chunks: list[dict[str, Any]],
        context_text: Optional[str] = None,
        deduplicate_evidence: bool = True,
        tracer: Any = None,
    ) -> dict[str, Any]:
        """Generates a grounded, cited answer for a query."""
        # 1. Context Assembly (Span 6)
        t0_ctx = time.time()
        # Normalize retrieved_chunks to flatten nested 'chunk' dict if present
        normalized_chunks = []
        for c in retrieved_chunks:
            if "chunk" in c and isinstance(c["chunk"], dict) and c["chunk"]:
                merged = dict(c["chunk"])
                if "score" in c and "score" not in merged:
                    merged["score"] = c["score"]
                if "chunk_id" in c and "chunk_id" not in merged:
                    merged["chunk_id"] = c["chunk_id"]
                normalized_chunks.append(merged)
            else:
                normalized_chunks.append(c)

        dropped_count = 0
        if deduplicate_evidence and normalized_chunks:
            normalized_chunks, dropped = dedupe_chunks(normalized_chunks)
            dropped_count = len(dropped)

        if not context_text:
            formatted_chunks = []
            for i, c in enumerate(normalized_chunks):
                doc_id = c.get("document_id") or c.get("doc_id") or "unknown"
                chunk_id = c.get("chunk_id", f"c_{i}")
                src = c.get("source_type", "unknown")
                url = c.get("source_url")
                body = (c.get("text") or c.get("content") or "").strip()
                # Bound chunk text to ~1,200 characters to keep total context comfortably within model context budget
                if len(body) > 1200:
                    body = body[:1200] + "... [truncated]"
                header_line = f"[Document ID: {doc_id} | Chunk ID: {chunk_id} | Source: {src}" + (f" | URL: {url}]" if url else "]")
                formatted_chunks.append(f"{header_line}\n{body}")
            context_text = "\n\n".join(formatted_chunks)

        t_ctx = time.time() - t0_ctx
        est_tokens = len(context_text.split()) * 4 // 3 if context_text else 0
        doc_count = len(set(c.get("document_id") for c in normalized_chunks if c.get("document_id")))
        if tracer:
            tracer.trace_context_assembly(
                doc_count=doc_count,
                chunk_count=len(normalized_chunks),
                estimated_tokens=est_tokens,
                dropped_duplicates=dropped_count,
                duration=t_ctx,
                success=True,
                start_time=t0_ctx,
            )

        if not normalized_chunks or not context_text.strip():
            if tracer:
                tracer.trace_llm_generation(
                    model_id=str(getattr(self.llama_cpp_provider, "model_path", self.model_name)),
                    provider=self.effective_provider,
                    temperature=self.temperature or 0.1,
                    max_tokens=self.max_tokens or 512,
                    duration=0.001,
                    token_count=0,
                    stop_reason="insufficient_evidence",
                    fallback_used=False,
                    success=True,
                )
                tracer.trace_citation_verification(
                    total_citations=0,
                    valid_citations=0,
                    invalid_citations=0,
                    is_grounded=True,
                    duration=0.001,
                    precision=None,
                    success=True,
                )
            return {
                "query": query,
                "answer": (
                    "Direct Answer:\n"
                    "The available campus records do not contain sufficient information to answer this question. "
                    "No relevant evidence was found.\n\n"
                    "Detailed Explanation:\n"
                    "The knowledge base retrieval returned no matching records.\n\n"
                    "Source References:\n"
                    "- None"
                ),
                "citations": [],
                "citation_validation": {
                    "all_citations": [],
                    "verified_citations": [],
                    "unverified_citations": [],
                    "precision": None,
                    "status": "no_citations_provided",
                },
                "is_grounded": True,
                "has_insufficient_evidence": True,
                "generation_metadata": {
                    "provider": self.effective_provider,
                    "model": getattr(self.llama_cpp_provider, "model_path", self.model_name),
                    "status": "insufficient_evidence",
                },
            }

        user_prompt = RAG_USER_TEMPLATE.format(
            context_text=context_text,
            query=query,
        )

        # 2. LLM Generation (Span 7)
        t0_gen = time.time()
        raw_response, call_meta = self._call_llm(RAG_SYSTEM_PROMPT, user_prompt)
        t_gen = time.time() - t0_gen
        gen_tokens = call_meta.get("completion_tokens") or (len(raw_response.split()) * 4 // 3 if raw_response else 0)
        prompt_tokens = call_meta.get("prompt_tokens")
        actual_model = str(call_meta.get("model_name") or call_meta.get("model") or self.model_name)
        if tracer:
            tracer.trace_llm_generation(
                model_id=actual_model,
                provider=str(call_meta.get("provider", self.effective_provider)),
                temperature=self.temperature or 0.1,
                max_tokens=self.max_tokens or 512,
                duration=t_gen,
                token_count=gen_tokens,
                prompt_tokens=prompt_tokens,
                stop_reason=call_meta.get("stop_reason"),
                fallback_used=call_meta.get("fallback_used", False),
                success=call_meta.get("status") in ("success", "fallback"),
                start_time=t0_gen,
            )

        # 3. Citation Verification (Span 8)
        t0_cite = time.time()
        citations = self.extract_citations(raw_response)
        val = self.verify_citations(citations, normalized_chunks)

        is_insufficient = is_refusal(raw_response)
        support = assess_support(raw_response, normalized_chunks)
        g_status, is_grounded = grounding_status(
            refusal=is_insufficient,
            citations=citations,
            validation=val,
            support=support,
        )
        t_cite = time.time() - t0_cite
        if tracer:
            tracer.trace_citation_verification(
                total_citations=len(citations),
                valid_citations=len(val.get("verified_citations", [])),
                invalid_citations=len(val.get("unverified_citations", [])),
                is_grounded=is_grounded,
                duration=t_cite,
                precision=val.get("precision"),
                success=True,
                start_time=t0_cite,
            )

        return {
            "query": query,
            "answer": raw_response,
            "citations": citations,
            "citation_validation": val,
            "is_grounded": is_grounded,
            "grounding_status": g_status,
            "evidence_support": support,
            "has_insufficient_evidence": is_insufficient,
            "generation_metadata": call_meta,
        }
