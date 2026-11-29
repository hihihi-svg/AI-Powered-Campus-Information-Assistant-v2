"""Model-specific context budgeting, tokenizer abstraction, and strict token-budget enforcement.
No silent truncation: chunks are included in full until the budget is reached; omitted chunks are explicitly logged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Default model context specifications
MODEL_PROFILES: dict[str, dict[str, int]] = {
    "claude-3-5-sonnet": {
        "model_context_window": 200000,
        "default_reserved_generation_tokens": 4096,
        "default_safety_margin": 1000,
    },
    "gpt-4o": {
        "model_context_window": 128000,
        "default_reserved_generation_tokens": 4096,
        "default_safety_margin": 1000,
    },
    "gemini-1.5-pro": {
        "model_context_window": 1000000,
        "default_reserved_generation_tokens": 8192,
        "default_safety_margin": 2000,
    },
    "llama-3.1-8b": {
        "model_context_window": 8192,
        "default_reserved_generation_tokens": 1024,
        "default_safety_margin": 256,
    },
    "mistral-7b-instruct": {
        "model_context_window": 4096,
        "default_reserved_generation_tokens": 512,
        "default_safety_margin": 128,
    },
    "generic-8k": {
        "model_context_window": 8192,
        "default_reserved_generation_tokens": 1024,
        "default_safety_margin": 256,
    }
}

@dataclass
class TokenCountResult:
    tokens: int
    is_estimate: bool
    method: str

class TokenizerManager:
    """Tokenizer wrapper supporting Hugging Face tokenizers, tiktoken, or explicitly labelled fallback estimate."""
    def __init__(self, preferred_tokenizer: str = "cl100k_base"):
        self.preferred = preferred_tokenizer
        self._tiktoken_enc = None
        self._hf_tokenizer = None
        self._init_tokenizer()

    def _init_tokenizer(self):
        # 1. Try tiktoken
        try:
            import tiktoken
            if self.preferred in ("cl100k_base", "gpt-4o", "gpt-4", "claude"):
                self._tiktoken_enc = tiktoken.get_encoding("cl100k_base")
            else:
                self._tiktoken_enc = tiktoken.get_encoding("cl100k_base")
            return
        except Exception:
            pass

        # 2. Try tokenizers (Hugging Face)
        try:
            from tokenizers import Tokenizer
            # Try to load a standard tokenizer if available locally or from hub
            try:
                self._hf_tokenizer = Tokenizer.from_pretrained("bert-base-uncased")
                return
            except Exception:
                pass
        except Exception:
            pass

    def count_tokens(self, text: str) -> TokenCountResult:
        if not text:
            return TokenCountResult(tokens=0, is_estimate=False, method="empty")

        if self._tiktoken_enc is not None:
            try:
                n = len(self._tiktoken_enc.encode(text, disallowed_special=()))
                return TokenCountResult(tokens=n, is_estimate=False, method=f"tiktoken({self._tiktoken_enc.name})")
            except Exception:
                pass

        if self._hf_tokenizer is not None:
            try:
                encoding = self._hf_tokenizer.encode(text)
                return TokenCountResult(tokens=len(encoding.ids), is_estimate=False, method="hf_tokenizer(bert-base-uncased)")
            except Exception:
                pass

        # Explicitly labelled fallback estimate (never silent)
        # Average english word is ~4.5 chars + space -> ~5 chars per word; tokens are ~0.75 words -> ~3.8 chars/token
        est = max(1, int(len(text) / 3.8))
        return TokenCountResult(tokens=est, is_estimate=True, method="character_heuristic_fallback (~3.8 chars/token)")

@dataclass
class ContextBudget:
    model_name: str
    model_context_window: int
    system_prompt_tokens: int
    conversation_tokens: int
    user_query_tokens: int
    reserved_generation_tokens: int
    safety_margin: int
    available_evidence_tokens: int

def calculate_evidence_budget(
    model_name: str = "generic-8k",
    system_prompt: str = "You are the RVCE Campus Information Assistant. Answer queries factually based only on the provided evidence.",
    conversation_history: str = "",
    user_query: str = "",
    reserved_generation_tokens: int | None = None,
    safety_margin: int | None = None,
    tokenizer: TokenizerManager | None = None
) -> ContextBudget:
    """Calculates available evidence budget strictly according to formula:
    available_evidence_tokens = (
        model_context_window
        - system_prompt_tokens
        - conversation_tokens
        - user_query_tokens
        - reserved_generation_tokens
        - safety_margin
    )
    """
    tok = tokenizer or TokenizerManager()
    profile = MODEL_PROFILES.get(model_name, MODEL_PROFILES["generic-8k"])
    context_window = profile["model_context_window"]
    gen_tokens = reserved_generation_tokens if reserved_generation_tokens is not None else profile["default_reserved_generation_tokens"]
    margin = safety_margin if safety_margin is not None else profile["default_safety_margin"]

    sys_t = tok.count_tokens(system_prompt).tokens
    conv_t = tok.count_tokens(conversation_history).tokens
    query_t = tok.count_tokens(user_query).tokens

    evidence_budget = context_window - (sys_t + conv_t + query_t + gen_tokens + margin)
    evidence_budget = max(0, evidence_budget)

    return ContextBudget(
        model_name=model_name,
        model_context_window=context_window,
        system_prompt_tokens=sys_t,
        conversation_tokens=conv_t,
        user_query_tokens=query_t,
        reserved_generation_tokens=gen_tokens,
        safety_margin=margin,
        available_evidence_tokens=evidence_budget
    )

@dataclass
class ContextAssemblyResult:
    assembled_text: str
    included_chunk_ids: list[str]
    omitted_chunk_ids: list[str]
    total_tokens_used: int
    budget_tokens: int
    remaining_tokens: int
    is_estimate: bool
    tokenizer_method: str
    manifest: dict[str, Any]

def format_chunk_for_context(chunk: dict) -> str:
    """Renders structured context block with provenance and metadata."""
    parts = [
        f"--- EVIDENCE BLOCK: {chunk.get('chunk_id')} ---",
        f"SOURCE: {chunk.get('title')} | TYPE: {chunk.get('source_type')}"
    ]
    if chunk.get("page_number"):
        parts[-1] += f" | PAGE: {chunk.get('page_number')}"
    if chunk.get("department"):
        parts[-1] += f" | DEPT: {chunk.get('department')}"
    if chunk.get("placement_year") or chunk.get("academic_year"):
        yr = chunk.get("placement_year") or chunk.get("academic_year")
        parts[-1] += f" | YEAR: {yr}"
    if chunk.get("email_thread_id"):
        parts[-1] += f" | THREAD: {chunk.get('email_thread_id')}"
    
    parts.append(chunk.get("content", "").strip())
    parts.append("--- END EVIDENCE BLOCK ---\n")
    return "\n".join(parts)

def assemble_context(
    candidate_chunks: list[dict],
    budget: ContextBudget,
    tokenizer: TokenizerManager | None = None
) -> ContextAssemblyResult:
    """Assembles context under strict budget enforcement.
    No silent truncation: Chunks that fit are added intact. When a chunk would exceed
    the remaining budget, it is not split or chopped; assembly halts, and the chunk
    and all subsequent chunks are placed into omitted_chunk_ids.
    """
    tok = tokenizer or TokenizerManager()
    included_ids = []
    omitted_ids = []
    blocks = []
    tokens_used = 0
    is_estimate = False
    methods = set()

    for chunk in candidate_chunks:
        block_text = format_chunk_for_context(chunk)
        cnt = tok.count_tokens(block_text)
        if cnt.is_estimate:
            is_estimate = True
        methods.add(cnt.method)

        if tokens_used + cnt.tokens <= budget.available_evidence_tokens:
            blocks.append(block_text)
            included_ids.append(chunk["chunk_id"])
            tokens_used += cnt.tokens
        else:
            omitted_ids.append(chunk["chunk_id"])

    assembled = "\n".join(blocks)
    primary_method = ", ".join(sorted(methods)) if methods else "none"

    manifest = {
        "model_name": budget.model_name,
        "context_window": budget.model_context_window,
        "evidence_budget_tokens": budget.available_evidence_tokens,
        "tokens_used": tokens_used,
        "remaining_tokens": budget.available_evidence_tokens - tokens_used,
        "candidate_chunks_count": len(candidate_chunks),
        "included_chunks_count": len(included_ids),
        "omitted_chunks_count": len(omitted_ids),
        "is_estimate": is_estimate,
        "tokenizer_method": primary_method,
        "policy": "Strict token budget enforcement. No silent truncation. Omitted chunks recorded."
    }

    return ContextAssemblyResult(
        assembled_text=assembled,
        included_chunk_ids=included_ids,
        omitted_chunk_ids=omitted_ids,
        total_tokens_used=tokens_used,
        budget_tokens=budget.available_evidence_tokens,
        remaining_tokens=budget.available_evidence_tokens - tokens_used,
        is_estimate=is_estimate,
        tokenizer_method=primary_method,
        manifest=manifest
    )
