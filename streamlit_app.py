"""RVCE Campus Information Assistant — Streamlit Interface.

Supports:
1. Thin-client mode connecting to FastAPI backend (Default / Streamlit Cloud Option B)
2. Direct in-process RAG pipeline mode (Optional local / self-hosted Option A)
3. Full citation, grounding, and metadata inspection
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import streamlit as st

# Configure logger
logger = logging.getLogger("streamlit_rvce")
logging.basicConfig(level=logging.INFO)

# Page configuration
st.set_page_config(
    page_title="RVCE Campus Information Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -----------------------------------------------------------------------------
# Configuration Resolution (Secrets -> Env Vars -> Defaults)
# -----------------------------------------------------------------------------
def get_config_val(key: str, default: Any) -> Any:
    """Retrieve config value prioritizing Streamlit secrets, then env vars, then defaults."""
    try:
        if hasattr(st, "secrets") and key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.getenv(key, default)

BACKEND_URL = str(get_config_val("BACKEND_URL", "http://127.0.0.1:8000")).rstrip("/")
DIRECT_RAG_MODE = str(get_config_val("DIRECT_RAG_MODE", "false")).lower() in ("true", "1", "yes")
REQUEST_TIMEOUT = int(get_config_val("REQUEST_TIMEOUT", 180))
DEFAULT_TOP_K = int(get_config_val("DEFAULT_TOP_K", 5))

# -----------------------------------------------------------------------------
# Direct RAG Singletons (Option A)
# -----------------------------------------------------------------------------
@st.cache_resource(show_spinner="Initializing in-process RAG Pipeline (Qdrant + FastEmbed + BM25)...")
def get_direct_retriever():
    """Initializes and caches HybridRetriever for direct mode."""
    try:
        from src.retrieval.hybrid import HybridRetriever
        return HybridRetriever()
    except Exception as e:
        logger.error("Failed to initialize direct HybridRetriever: %s", e)
        return None

@st.cache_resource(show_spinner="Loading local Qwen2.5-1.5B GGUF model via llama.cpp...")
def get_direct_generator():
    """Initializes and caches LLMAnswerGenerator for direct mode."""
    try:
        from src.generation.generator import LLMAnswerGenerator
        model_path = Path("models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
        if not model_path.exists():
            return None
        return LLMAnswerGenerator(
            provider="llama_cpp",
            model_path=str(model_path),
            context_length=4096,
            temperature=0.1,
            max_tokens=512,
            allow_fallback=False,
        )
    except Exception as e:
        logger.error("Failed to initialize direct LLMAnswerGenerator: %s", e)
        return None

# -----------------------------------------------------------------------------
# Service Health Check Function
# -----------------------------------------------------------------------------
def check_system_health() -> Dict[str, Any]:
    """Check system status based on active mode."""
    if DIRECT_RAG_MODE:
        model_path = Path("models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
        retriever = get_direct_retriever()
        points = retriever.vector_store.count() if retriever and hasattr(retriever, "vector_store") else 0
        model_ok = model_path.exists() and model_path.stat().st_size > 10_000_000
        return {
            "status": "healthy" if model_ok and points > 0 else "degraded",
            "mode": "Direct In-Process RAG (Option A)",
            "model_loaded": model_ok,
            "qdrant_points": points,
            "collection_name": "rvce_campus_knowledge",
            "backend_url": "N/A (Local In-Memory)",
        }
    else:
        try:
            resp = requests.get(f"{BACKEND_URL}/health", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                data["mode"] = "FastAPI Backend Client (Option B)"
                data["backend_url"] = BACKEND_URL
                return data
            return {
                "status": "unhealthy",
                "mode": "FastAPI Backend Client (Option B)",
                "error": f"HTTP {resp.status_code}",
                "backend_url": BACKEND_URL,
                "model_loaded": False,
                "qdrant_points": 0,
            }
        except requests.exceptions.RequestException as e:
            return {
                "status": "disconnected",
                "mode": "FastAPI Backend Client (Option B)",
                "error": str(e),
                "backend_url": BACKEND_URL,
                "model_loaded": False,
                "qdrant_points": 0,
            }

# -----------------------------------------------------------------------------
# Query Execution Router
# -----------------------------------------------------------------------------
def execute_query(query_text: str, top_k: int = 5) -> Dict[str, Any]:
    """Execute query either via FastAPI backend or direct in-process RAG."""
    if not query_text or not query_text.strip():
        return {
            "query": query_text,
            "answer": "Please enter a valid question regarding RVCE campus information.",
            "is_grounded": False,
            "citations": [],
            "verified_citations": [],
            "retrieved_chunk_count": 0,
            "retrieved_doc_ids": [],
            "latency_seconds": 0.0,
            "error": "Empty query",
        }

    # Mode 1: Direct in-process execution (Option A)
    if DIRECT_RAG_MODE:
        retriever = get_direct_retriever()
        generator = get_direct_generator()
        if not retriever or not generator:
            return {
                "query": query_text,
                "answer": "Direct RAG pipeline is unavailable: missing retriever or GGUF model artifact.",
                "is_grounded": False,
                "citations": [],
                "verified_citations": [],
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "latency_seconds": 0.0,
                "error": "Pipeline uninitialized",
            }

        start_time = time.time()
        retrieved_chunks = retriever.retrieve(query=query_text, top_k=top_k)
        if not retrieved_chunks:
            return {
                "query": query_text,
                "answer": "No relevant campus records or circulars were found matching your query.",
                "is_grounded": False,
                "citations": [],
                "verified_citations": [],
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "latency_seconds": round(time.time() - start_time, 2),
            }

        result = generator.generate_answer(
            query=query_text,
            retrieved_chunks=retrieved_chunks,
            temperature=0.1,
            max_tokens=512,
        )
        return {
            "query": query_text,
            "answer": result.get("answer", ""),
            "is_grounded": result.get("is_grounded", False),
            "citations": result.get("citations", []),
            "verified_citations": result.get("verified_citations", []),
            "unverified_citations": result.get("unverified_citations", []),
            "retrieved_chunk_count": len(retrieved_chunks),
            "retrieved_doc_ids": [c.get("document_id") for c in retrieved_chunks if c.get("document_id")],
            "retrieved_chunks": retrieved_chunks,
            "latency_seconds": round(time.time() - start_time, 2),
            "provider": result.get("provider", "llama_cpp"),
        }

    # Mode 2: FastAPI client execution (Option B - Streamlit Community Cloud)
    else:
        payload = {"query": query_text, "top_k": top_k}
        t0 = time.time()
        try:
            resp = requests.post(
                f"{BACKEND_URL}/query",
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                data = resp.json()
                if "latency_seconds" not in data or data["latency_seconds"] == 0:
                    data["latency_seconds"] = round(time.time() - t0, 2)
                return data
            else:
                err_msg = f"Backend returned HTTP {resp.status_code}"
                try:
                    err_json = resp.json()
                    if "detail" in err_json:
                        err_msg += f": {err_json['detail']}"
                except Exception:
                    pass
                return {
                    "query": query_text,
                    "answer": f"**System Error:** {err_msg}",
                    "is_grounded": False,
                    "citations": [],
                    "verified_citations": [],
                    "retrieved_chunk_count": 0,
                    "retrieved_doc_ids": [],
                    "latency_seconds": round(time.time() - t0, 2),
                    "error": err_msg,
                }
        except requests.exceptions.Timeout:
            return {
                "query": query_text,
                "answer": f"**Timeout Error:** Generation exceeded {REQUEST_TIMEOUT} seconds. The CPU model might be under heavy load.",
                "is_grounded": False,
                "citations": [],
                "verified_citations": [],
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "latency_seconds": round(time.time() - t0, 2),
                "error": "Request timed out",
            }
        except requests.exceptions.ConnectionError:
            return {
                "query": query_text,
                "answer": f"**Connection Error:** Unable to reach FastAPI backend at `{BACKEND_URL}`. Ensure backend is running.",
                "is_grounded": False,
                "citations": [],
                "verified_citations": [],
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "latency_seconds": round(time.time() - t0, 2),
                "error": "Connection refused",
            }
        except Exception as e:
            return {
                "query": query_text,
                "answer": f"**Unexpected Error:** {str(e)}",
                "is_grounded": False,
                "citations": [],
                "verified_citations": [],
                "retrieved_chunk_count": 0,
                "retrieved_doc_ids": [],
                "latency_seconds": round(time.time() - t0, 2),
                "error": str(e),
            }

# -----------------------------------------------------------------------------
# Sidebar
# -----------------------------------------------------------------------------
with st.sidebar:
    st.image("https://upload.wikimedia.org/wikipedia/en/thumb/8/87/R.V._College_of_Engineering_logo.svg/220px-R.V._College_of_Engineering_logo.svg.png", width=90)
    st.title("RVCE Campus Assistant")
    st.markdown("---")

    # System Status Indicator
    health = check_system_health()
    st.subheader("System Status")
    status_color = "🟢" if health.get("status") == "healthy" else ("🟡" if health.get("status") == "degraded" else "🔴")
    st.markdown(f"**Status:** {status_color} `{health.get('status', 'unknown').upper()}`")
    st.markdown(f"**Architecture Mode:** `{health.get('mode')}`")
    
    if health.get("qdrant_points", 0) > 0:
        st.markdown(f"**Indexed Knowledge Points:** `{health.get('qdrant_points'):,}`")
    if health.get("collection_name"):
        st.markdown(f"**Collection:** `{health.get('collection_name')}`")
    if health.get("backend_url"):
        st.markdown(f"**Endpoint:** `{health.get('backend_url')}`")

    if health.get("error"):
        st.error(f"Alert: {health.get('error')}")

    st.markdown("---")

    # Knowledge Base Overview
    st.subheader("Knowledge Sources")
    st.markdown("""
    - **Academic Circulars & Notices**: Exam timetables, fee extensions, scheme rules.
    - **Placement Statistics**: Historical company visits, offer metrics, departmental averages.
    - **Faculty & Leadership**: Principal, HoDs, deans, and administration directories.
    - **Campus Facilities**: Library, hostel rules, gym, clubs, transport routes.
    """)

    st.markdown("---")

    # Retrieval Pipeline Overview
    st.subheader("Retrieval Architecture")
    st.markdown("""
    - **Dense Semantic Retrieval**: FastEmbed ONNX `BAAI/bge-small-en-v1.5` (384-dim).
    - **Lexical Search**: BM25 keyword matching over 10,009 chunks.
    - **Exact Matcher**: Regex extraction for department & circular codes.
    - **Signal Fusion**: Reciprocal Rank Fusion (RRF, k=60).
    - **Local Inference**: Qwen2.5-1.5B-Instruct GGUF Q4_K_M via `llama.cpp`.
    """)

    st.markdown("---")

    # Deployment Info
    st.subheader("Deployment Profile")
    st.markdown("""
    - **Frontend:** Streamlit 1.50+
    - **Recommended Cloud Tier:** Option B (Decoupled Client)
    - **Target Environment:** Streamlit Community Cloud + Backend
    """)

    # Clear Chat Button
    if st.button("🧹 Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# -----------------------------------------------------------------------------
# Main Chat Area
# -----------------------------------------------------------------------------
st.title("🎓 RVCE Campus Information Assistant")
st.caption("AI-powered campus intelligence answering from official circulars, placement records, and institutional pages.")

# Initialize conversation history in session state
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Hello! I am the RVCE Campus Information Assistant. You can ask me about campus leadership, placement statistics, academic schemes, fee deadlines, or campus departments.",
            "citations": [],
            "verified_citations": [],
            "retrieved_doc_ids": [],
            "latency_seconds": None,
        }
    ]

# Display existing messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        
        # Display citation pill badges if assistant message has citations
        if msg["role"] == "assistant":
            citations = msg.get("citations", [])
            verified = msg.get("verified_citations", [])
            doc_ids = msg.get("retrieved_doc_ids", [])
            
            if citations or doc_ids:
                with st.expander("📚 Verified Source Documents & Citations", expanded=False):
                    if verified:
                        st.markdown("**Strictly Verified Citations:**")
                        for c in verified:
                            st.markdown(f"- ✅ `{c}`")
                    elif citations:
                        st.markdown("**Document Citations:**")
                        for c in citations:
                            st.markdown(f"- 📄 `{c}`")
                    
                    if doc_ids:
                        st.markdown("**Referenced Knowledge IDs:**")
                        for did in set(doc_ids):
                            st.markdown(f"- 🏷️ `{did}`")
            
            if msg.get("latency_seconds"):
                st.caption(f"⏱️ Generated in {msg['latency_seconds']}s")

# User chat input
if prompt := st.chat_input("Ask a question about RVCE (e.g., 'Who is the principal of RVCE?'):"):
    # Append user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Process assistant response with loading indicator
    with st.chat_message("assistant"):
        with st.spinner("Searching campus documents and generating answer..."):
            response_data = execute_query(prompt, top_k=DEFAULT_TOP_K)

        answer_text = response_data.get("answer", "No response generated.")
        st.markdown(answer_text)

        citations = response_data.get("citations", [])
        verified = response_data.get("verified_citations", [])
        doc_ids = response_data.get("retrieved_doc_ids", [])
        latency = response_data.get("latency_seconds")

        # Source citations and document metadata expander
        if citations or doc_ids or response_data.get("retrieved_chunks"):
            with st.expander("📚 Verified Source Documents & Citations", expanded=True):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Citations Found:**")
                    if verified:
                        for c in verified:
                            st.markdown(f"- ✅ `{c}` (Grounding Confirmed)")
                    elif citations:
                        for c in citations:
                            st.markdown(f"- 📄 `{c}`")
                    else:
                        st.markdown("*No explicit citation tags in text*")

                with col2:
                    st.markdown("**Retrieved Document Keys:**")
                    if doc_ids:
                        for did in set(doc_ids):
                            st.markdown(f"- 🏷️ `{did}`")
                    else:
                        st.markdown("*None*")

                # If retrieved_chunks are available, display chunk details
                chunks = response_data.get("retrieved_chunks", [])
                if chunks:
                    st.markdown("---")
                    st.markdown("**Evidence Chunks Preview:**")
                    for idx, ch in enumerate(chunks[:3], 1):
                        st.markdown(f"**Chunk {idx}:** `{ch.get('chunk_id')}` (Method: `{ch.get('method', 'hybrid')}`)")
                        st.text((ch.get("content") or ch.get("text") or "")[:250] + "...")

        if latency:
            st.caption(f"⏱️ Generated in {latency}s")

        # Save assistant message to session state
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer_text,
            "citations": citations,
            "verified_citations": verified,
            "retrieved_doc_ids": doc_ids,
            "latency_seconds": latency,
        })
