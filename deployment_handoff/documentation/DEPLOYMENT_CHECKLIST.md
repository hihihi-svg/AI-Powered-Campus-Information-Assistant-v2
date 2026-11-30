# Deployment Checklist for Target Machine
## RVCE Campus Information Assistant

Follow this step-by-step checklist to deploy the AI-Powered Campus Information Assistant on a new machine (Windows 10/11 with Docker Desktop & WSL2, or Linux Ubuntu 22.04+).

---

## Pre-requisites

- [ ] **Docker Engine & Docker Compose:** Docker Compose v2.20+ installed.
- [ ] **Memory (RAM):** Minimum 8 GB available RAM (16 GB recommended for running monitoring stack + LLM inference concurrently).
- [ ] **Disk Space:** Minimum 10 GB free disk space (accounting for Docker images, vector database, and GGUF model).
- [ ] **Python:** Python 3.10 or 3.11 installed (for running restoration and verification scripts).
- [ ] **WSL2 (Windows only):** Docker Desktop configured with WSL2 backend.

---

## Step 1: Extract Handoff Package

- [ ] Unzip `RVCE_Campus_Assistant_Deployment_Handoff.zip` into your target workspace directory:
  ```bash
  unzip RVCE_Campus_Assistant_Deployment_Handoff.zip -d rvce_campus_assistant
  cd rvce_campus_assistant
  ```

---

## Step 2: Restore Data & Vector Database

- [ ] Run the DVC & Knowledge Base asset restoration script:
  ```bash
  python deployment_handoff/scripts/restore_dvc_assets.py
  ```
- [ ] Run the Qdrant embedded collection restoration script:
  ```bash
  python deployment_handoff/scripts/restore_qdrant.py
  ```
- [ ] Confirm the console output displays:
  ```text
  [VERIFIED] SQLite Integrity Check: ok
  [VERIFIED] Qdrant Point Count: 10,009
  ```

---

## Step 3: Download Local LLM Model

- [ ] Download the official Qwen2.5-1.5B-Instruct GGUF model binary:
  ```bash
  mkdir -p models
  curl -L -o models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
    https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
  ```
- [ ] Verify SHA-256 hash:
  ```bash
  # Linux / WSL2:
  sha256sum models/qwen2.5-1.5b-instruct-q4_k_m.gguf
  # Expected: 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e
  ```

---

## Step 4: Verify Deployment Assets

- [ ] Run the automated verification script:
  ```bash
  python deployment_handoff/scripts/verify_deployment_assets.py
  ```
- [ ] Confirm all checks show `[OK]` with zero missing items.

---

## Step 5: Configure Environment Variables

- [ ] Copy the template configuration:
  ```bash
  cp deployment_handoff/config/.env.example .env
  ```
- [ ] Edit `.env` if custom ports or credentials are desired (default values work out-of-the-box).

---

## Step 6: Launch Docker Stack

- [ ] Start the complete containerized stack:
  ```bash
  docker compose up -d
  ```
- [ ] Wait approximately 30-45 seconds for model and retriever pre-warming.
- [ ] Check container status:
  ```bash
  docker compose ps
  ```

---

## Step 7: Verify Running Application

- [ ] Check API health endpoint:
  ```bash
  curl http://localhost:8000/health
  # Expected response: {"status":"healthy","model_loaded":true,"qdrant_points":10009,...}
  ```
- [ ] Run a test query:
  ```bash
  curl -X POST http://localhost:8000/query \
    -H "Content-Type: application/json" \
    -d '{"query": "Who is the principal of RVCE?"}'
  ```
- [ ] Open the web interfaces in your browser:
  - **FastAPI Web UI:** `http://localhost:8000`
  - **OpenAPI Swagger Docs:** `http://localhost:8000/docs`
  - **Streamlit Web UI:** `http://localhost:8501`
  - **Grafana Monitoring Dashboard:** `http://localhost:3000` (Login: `admin` / `admin`)
  - **Prometheus Metrics:** `http://localhost:9090`
  - **MLflow Tracking Server:** `http://localhost:5000`
