# Streamlit Deployment & Operations Guide
**Project:** RVCE Campus Information Assistant  
**Revision:** 1.0.0  
**Target Platform:** Streamlit Community Cloud (Free Tier) & Local Development  

---

## 1. Architecture Decision: Option A vs. Option B

When deploying the RVCE Campus Information Assistant with Streamlit, two architectural models were rigorously evaluated:

### 1.1 Architectural Comparison

| Dimension | Option A: Single Monolithic Streamlit Deployment | Option B: Decoupled Frontend + Backend (Recommended) |
| :--- | :--- | :--- |
| **Topology** | Streamlit UI + Qdrant + FastEmbed + Qwen GGUF inside one container | Streamlit Cloud UI communicates via REST API to FastAPI Backend |
| **RAM Requirement** | **~2.8 GB – 3.5 GB** (GGUF model: 1.06 GB, Qdrant/BM25: 800 MB, FastEmbed: 150 MB, Streamlit runtime: 400 MB) | **~150 MB – 250 MB** on Streamlit Cloud; Backend hosts compute |
| **Free-Tier Compatibility** | ❌ **Infeasible on Streamlit Cloud** (Streamlit Cloud free tier enforces a strict **1.0 GB RAM** hard limit; triggers immediate `OOMKilled` / SIGKILL) |  **100% Compatible with Streamlit Cloud Free Tier** |
| **File Size / GitHub Limits** | ❌ Fails (GGUF model is 1.06 GB; GitHub repo limit is 100 MB/file without Git LFS) |  Clean repository without binary blobs |
| **Local Disk Persistence** | ❌ Ephemeral (Streamlit Cloud resets local disk on rebuilds) |  Vector database and embedding cache persist safely on the backend host |
| **Cold-Start Time** | 3 – 5 minutes (compiling llama.cpp wheels, loading 1.06 GB model, reading 10,009 chunks) | < 5 seconds (instant UI load, connects to warm backend) |

### 1.2 Final Architecture Decision
**Option B (Decoupled Architecture)** is selected as the production architecture for Streamlit Community Cloud.  
- **Streamlit Community Cloud** hosts `streamlit_app.py` as a lightweight, reactive chat interface.
- **FastAPI Backend** (running in Docker, on a self-hosted cloud instance, or locally) manages the heavy computational workloads: Qdrant vector store (10,009 points), BM25 lexical search, FastEmbed ONNX, and local CPU Qwen 2.5 1.5B GGUF inference.
- **Dual-Mode Grace**: For local development or self-hosted VMs with 8GB+ RAM, `streamlit_app.py` supports `DIRECT_RAG_MODE=true` to run everything directly in a single process.

---

## 2. Inventory of Streamlit Artifacts

- [streamlit_app.py](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/streamlit_app.py): Main application entrypoint containing ChatGPT-style chat interface, source citations, document metadata inspection, and backend router.
- [.streamlit/config.toml](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/.streamlit/config.toml): UI theme styling (brand blue `#2563EB`, background `#FFFFFF`) and server configuration.
- [.streamlit/secrets.toml.example](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/.streamlit/secrets.toml.example): Template for Streamlit secrets configuration.
- [.env.streamlit.example](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/.env.streamlit.example): Environment variable definitions for local setups.
- [tests/test_streamlit_integration.py](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/tests/test_streamlit_integration.py): Automated test suite verifying health checks, query execution, citations, and error handling.

---

## 3. Local Setup & Execution Guide (Windows PowerShell)

### 3.1 Install Dependencies
Ensure `streamlit` is installed in your Python environment:
```powershell
pip install -r requirements.txt
```

### 3.2 Ensure Backend is Running
The Streamlit app connects to the FastAPI backend. Start the backend either via Docker or native Python:

**Option 1: Using Docker Stack (Recommended)**
```powershell
.\scripts\docker_start.bat
# Or: docker compose up -d
```

**Option 2: Using Native Python**
```powershell
uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --workers 1
```

Verify backend readiness:
```powershell
curl.exe http://127.0.0.1:8000/health
```

### 3.3 Launch Streamlit Locally
Run the Streamlit application:
```powershell
streamlit run streamlit_app.py
```
Streamlit will automatically launch in your browser at:
`http://localhost:8501`

---

## 4. Configuration & Secrets Management

Configuration parameters are automatically resolved in order of priority:
1. Streamlit Secrets (`st.secrets`)
2. Environment Variables (`os.getenv`)
3. Built-in defaults

### Available Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `BACKEND_URL` | string | `http://127.0.0.1:8000` | Target FastAPI backend URL (e.g., `https://your-backend-service.com`) |
| `DIRECT_RAG_MODE` | boolean | `false` | When `true`, executes in-process RAG rather than calling the API |
| `REQUEST_TIMEOUT` | integer | `180` | Max timeout in seconds for CPU generation |
| `DEFAULT_TOP_K` | integer | `5` | Number of context chunks retrieved per query |

---

## 5. Streamlit Community Cloud Deployment Steps

Follow these exact steps to deploy on Streamlit Community Cloud:

### Step 1: Push Code to GitHub
Ensure all new Streamlit files are committed and pushed to your GitHub repository:
```powershell
git add streamlit_app.py .streamlit/config.toml .streamlit/secrets.toml.example .env.streamlit.example requirements.txt tests/test_streamlit_integration.py STREAMLIT_DEPLOYMENT_GUIDE.md
git commit -m "feat(streamlit): add Streamlit Community Cloud deployment support"
git push origin main
```

### Step 2: Create App on Streamlit Community Cloud
1. Navigate to [share.streamlit.io](https://share.streamlit.io/) and log in with your GitHub account.
2. Click **New app**.
3. Select your repository: `hihihi-svg/AI-Powered-Campus-Information-Assistant` (or your active fork).
4. Select branch: `main`.
5. Set Main file path: `streamlit_app.py`.
6. Expand **Advanced settings** (or click **Settings -> Secrets** after creation).

### Step 3: Configure Cloud Secrets
In the **Secrets** section, configure your deployed backend URL:
```toml
BACKEND_URL = "https://<your-deployed-fastapi-backend-url>"
DIRECT_RAG_MODE = false
REQUEST_TIMEOUT = 180
DEFAULT_TOP_K = 5
```
*Note: If you run your backend on a cloud host (Render, Railway, Fly.io, or an AWS EC2 / GCP Compute instance), provide its HTTPS URL above.*

### Step 4: Deploy & Verify
1. Click **Deploy!**
2. Monitor the build logs. Streamlit will install `requirements.txt` and launch the app in seconds.
3. Access your public app at: `https://<your-app-name>.streamlit.app`.

---

## 6. Troubleshooting & Operational FAQ

### Error: `Connection Error: Unable to reach FastAPI backend`
- **Cause**: Streamlit cannot connect to the specified `BACKEND_URL`.
- **Fix**: Check that the backend server is running and accessible over the network. If running on Streamlit Cloud, the backend cannot point to `http://localhost:8000` (which is the container itself); it must point to a publicly routable HTTPS endpoint or an ngrok/Cloudflare tunnel during testing.

### Error: `Timeout Error: Generation exceeded 180 seconds`
- **Cause**: Heavy queries on CPU with 512 completion tokens can take up to 2-3 minutes.
- **Fix**: Increase `REQUEST_TIMEOUT = 240` in secrets or decrease `top_k = 3` to reduce context length.

### Error: Streamlit Cloud App Crashes (`Out of Memory` / SIGKILL)
- **Cause**: Attempting to enable `DIRECT_RAG_MODE = true` on Streamlit Cloud free tier. Loading Qwen GGUF (1.06 GB) and Qdrant (800 MB) exceeds the 1.0 GB memory ceiling.
- **Fix**: Keep `DIRECT_RAG_MODE = false` so Streamlit Cloud acts purely as a thin client.

---

## 7. Verification Test Suite

Run the automated integration test suite to verify frontend-backend interaction:
```powershell
python tests/test_streamlit_integration.py
```
Output:
```text
Ran 4 tests in 33.714s
OK
[Streamlit Health Check]: {'status': 'healthy', 'qdrant_points': 10009, 'mode': 'FastAPI Backend Client (Option B)'}
[Streamlit Query Result]:
Answer: The principal of RVCE is Dr. K.N. Subramanya...
Doc IDs: ['doc_rvcesite_85c846dcd704', 'doc_email_00322_700c9d8f55']
```
