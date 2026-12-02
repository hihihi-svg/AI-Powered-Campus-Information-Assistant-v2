# Testing Strategy & Pytest Marker Architecture

## 1. Repository Audit Summary (Why Tests Are Separated)

A clean GitHub-hosted runner does **not** contain gitignored production assets:
- Production corpus (`data/canonical/campus_knowledge.jsonl`, `data/chunks/campus_chunks.jsonl`)
- Disk Qdrant vector index (`data/vector_store/qdrant/`)
- Local 1 GB GGUF weights (`models/qwen2.5-1.5b-instruct-q4_k_m.gguf`)
- Production MLflow store (`mlruns/`) or live FastAPI daemon (`localhost:8000`)

Rather than weakening assertions or skipping tests silently, `pytest.ini` and `tests/conftest.py` partition all tests into **8 explicit pytest markers**:

| Marker | Test Files | Runs In | External / Heavy Requirements |
|---|---|---|---|
| `unit` | `test_ci_config_and_dvc.py`, `test_generation.py`, `test_llama_cpp_generation.py`, `test_langsmith_tracer.py`, `test_grafana_dashboard_compatibility.py`, `test_retrieval.py` (4/5), `test_benchmark_and_drift.py` (5/12) | `ci.yml` | None (`requirements-ci.txt` only) |
| `dpdp` | `test_dpdp_governance.py` | `ci.yml` | Isolated `tmp_path` SQLite + FastAPI `TestClient` |
| `river_drift` | `test_river_drift.py`, `test_section_e_and_river_audit.py` | `ci.yml` | `river`, `prometheus-client`, isolated `tmp_path` + mocked retriever/generator |
| `mlflow` | `test_mlflow_tracking.py` | `ci.yml` | `mlflow` (`MLFLOW_ALLOW_FILE_STORE=true`), `tmp_path` tracking store |
| `backend_integration` | `test_dpdp_governance.py`, `test_river_drift.py`, `test_section_e_and_river_audit.py` | `ci.yml` | FastAPI `TestClient` with controlled mocks |
| `retrieval_integration` | `test_retrieval.py` (4/5), `test_ml_validation_suite.py` | `ml-validation.yml` | In-memory / temp-dir Qdrant + `BAAI/bge-small-en-v1.5` |
| `ml_validation` | `test_ml_validation_suite.py`, `tests/evaluation/test_deepeval_integration.py` | `ml-validation.yml` | `requirements-ml-ci.txt` (`fastembed`, `qdrant-client`, `deepeval`) |
| `rag_benchmark` | `test_api_endpoints.py`, `test_streamlit_integration.py`, `test_embeddings.py`, `test_chunking.py`, `test_cleaning.py`, `test_ingestion.py`, `test_retrieval.py::test_hybrid_retriever_pipeline`, `test_benchmark_and_drift.py` (corpus-dependent tests) | Local / Azure VM only | Requires production corpus, disk Qdrant, or live FastAPI backend |

## 2. Running Test Groups Locally

```powershell
$env:MLFLOW_ALLOW_FILE_STORE="true"

# Ordinary CI groups
pytest -m "unit"
pytest -m "dpdp"
pytest -m "river_drift"
pytest -m "mlflow"

# ML Validation group (requires fastembed, qdrant-client, deepeval)
pytest -m "ml_validation"

# Production-corpus / live-service suite (local workstation or Azure VM only)
pytest -m "rag_benchmark"
```

## 3. Note on `llama-cpp-python` in CI

`src/generation/providers/llama_cpp_provider.py` imports `llama_cpp` lazily at model-load time. All 10 tests in `tests/test_llama_cpp_generation.py` verify prompt formatting, citation validation, hallucination defense, timeout handling, and load-failure handling without needing a compiled C++ wheel or 1 GB `.gguf` file. If an integration job later requires real `llama-cpp-python` on Linux CPU runners, install prebuilt CPU wheels via:

```bash
pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```
