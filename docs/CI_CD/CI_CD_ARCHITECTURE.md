# CI/CD Architecture — RVCE Campus Information Assistant V2

## 1. Design Philosophy

This GitHub Actions CI/CD architecture introduces automated software quality, ML pipeline validation, container verification, and gated Azure continuous deployment **without disturbing the live Azure VM deployment, Qdrant vector store, MLflow tracking history, Grafana dashboards, Prometheus TSDB, or `.env` secrets**.

Because this is a CPU-based local-LLM RAG system with large gitignored production artifacts (`qwen2.5-1.5b-instruct-q4_k_m.gguf`, `data/vector_store/qdrant`, `data/chunks/campus_chunks.jsonl`, `mlruns/`), pipelines are **tiered by execution cost and data dependency**:

```mermaid
flowchart LR
    A["Push / PR to main"] --> B["ci.yml (Fast CI, ~2 min)"]
    A -->|ML paths changed| C["ml-validation.yml (Real BGE + Qdrant + DeepEval + River)"]
    A -->|Docker/monitoring changed| D["docker-validation.yml (Compose + Hadolint + promtool + Build)"]
    B -->|CI green on main| E{"ENABLE_AZURE_DEPLOY == true & Env Approval?"}
    E -->|No (Default Safe State)| F["Skipped — Production Untouched"]
    E -->|Yes (Approved)| G["deploy-azure.yml (Non-Destructive SSH Rollout)"]
```

## 2. Workflow Inventory

| Workflow File | Triggers | Runner Requirements | Purpose |
|---|---|---|---|
| `.github/workflows/ci.yml` | Push/PR to `main`, `workflow_dispatch` | Pure-wheel `requirements-ci.txt` (Python 3.11) | Syntax (`compileall`), lint (`ruff`), secret/hygiene guard, DVC metadata check, isolated pytest (`unit`, `dpdp`, `river_drift`, `mlflow`), JUnit artifacts |
| `.github/workflows/ml-validation.yml` | ML path changes on `main`, `workflow_dispatch` | `requirements-ml-ci.txt` (`fastembed`, `qdrant-client`, `deepeval`) + cached ONNX weights | Real 384-dim `BAAI/bge-small-en-v1.5`, isolated temp Qdrant dense + BM25 + Exact Entity + RRF, retrieval metrics, MLflow temp store, DeepEval config, River ADWIN/KSWIN, 40Q/96Q dataset integrity |
| `.github/workflows/docker-validation.yml` | Docker/monitoring path changes, `workflow_dispatch` | Ubuntu Docker + Hadolint + `promtool` + Buildx | Job 1: fast `docker compose config`, Hadolint, `.dockerignore` hygiene, Prometheus `promtool` checks. Job 2: full backend image build, directory & Python import check |
| `.github/workflows/deploy-azure.yml` | `workflow_run` after `CI` succeeds on `main`, `workflow_dispatch` | `production-azure` Environment + 4 Secrets + `ENABLE_AZURE_DEPLOY=true` | Safe fast-forward `git pull`, conditional image build, non-destructive `docker compose up -d`, localhost health verification across all 7 services |

## 3. Security & Data-Preservation Controls

- **Least-Privilege Tokens:** Every workflow explicitly declares `permissions: contents: read`.
- **Concurrency Guards:** CI/ML/Docker workflows cancel stale runs per branch; `deploy-azure.yml` serializes production deployments (`cancel-in-progress: false`).
- **Deployment Disabled by Default:** `deploy-azure.yml` will never run until both `vars.ENABLE_AZURE_DEPLOY == 'true'` and the `production-azure` GitHub Environment are explicitly configured.
- **Zero Destructive Commands:** `docker compose down -v`, `docker volume prune`, `docker system prune`, `.env` overwrites, Qdrant resets, and MLflow resets are strictly prohibited.
- **Private Admin Services:** MLflow (`5000`), Grafana (`3000`), Prometheus (`9090`), cAdvisor (`8080`), and Node Exporter (`9100`) remain private behind Azure NSG rules and are verified only over `127.0.0.1` via SSH.
