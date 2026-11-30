# Deployment Troubleshooting & Diagnostics
## RVCE Campus Information Assistant

This runbook resolves common issues encountered when deploying the assistant on a new host machine.

---

## 1. Storage Folder Already Locked by Another Qdrant Client

### Symptom:
`RuntimeError: Storage folder data/vector_store/qdrant is already accessed by another instance of Qdrant client`

### Cause:
Embedded Qdrant uses an exclusive file lock (`.lock` via `portalocker`) on SQLite database files. Only one process can open `data/vector_store/qdrant` at a time.

### Solution:
1. Check if another container or local Python process is running:
   ```bash
   docker ps
   ```
2. Stop competing instances:
   ```bash
   docker stop rvce-backend
   ```
3. If an orphaned container or terminated process left a stale `.lock` file:
   ```bash
   rm -f data/vector_store/qdrant/.lock
   ```
4. Restart `rvce-backend`:
   ```bash
   docker start rvce-backend
   ```

---

## 2. Port Conflicts (Ports 8000, 3000, 9090, 8080)

### Symptom:
`Error starting userland proxy: listen tcp4 0.0.0.0:8000: bind: address already in use`

### Cause:
A local web server or another application is occupying one of the required host ports:
- `8000`: FastAPI Backend
- `3000`: Grafana
- `9090`: Prometheus
- `9100`: Node Exporter
- `8080`: cAdvisor
- `5000`: MLflow

### Solution:
1. Identify which process occupies the port:
   - **Windows:** `netstat -ano | findstr :8000`
   - **Linux:** `sudo lsof -i :8000`
2. Change the host port mapping in `docker-compose.yml`:
   ```yaml
   ports:
     - "8001:8000"  # Changes host port to 8001
   ```

---

## 3. High CPU / Inference Latency During Generation

### Symptom:
Queries take >45 seconds or Docker CPU spikes significantly.

### Cause:
Local LLM generation runs on CPU using `llama.cpp`. On multi-core machines, unrestricted thread pools cause CPU cache thrashing.

### Solution:
Thread controls are pre-configured in `src/generation/providers/llama_cpp_provider.py` and `docker-compose.yml`:
- `LLM_THREADS=4`
- `OMP_NUM_THREADS=4`
- `OPENBLAS_NUM_THREADS=4`
- `OMP_WAIT_POLICY=PASSIVE`
Ensure Docker Desktop has at least 4 virtual CPU cores allocated under **Settings > Resources > Advanced**.

---

## 4. Qdrant Points Count Reports 0 or Collection Missing

### Symptom:
`qdrant_points: 0` in `/health` or empty retrieval results.

### Cause:
The embedded database file was not copied to `data/vector_store/qdrant/collection/rvce_campus_knowledge/storage.sqlite`.

### Solution:
Run the automated restore script:
```bash
python deployment_handoff/scripts/restore_qdrant.py
```
Verify that `storage.sqlite` has a non-zero file size (~57 MB) and SQLite integrity check returns `ok`.

---

## 5. Model File Checksum Mismatch

### Symptom:
`verify_deployment_assets.py` reports `HASH MISMATCH for model`.

### Cause:
The model download was interrupted or a different quantization was downloaded.

### Solution:
Delete the incomplete file and re-download:
```bash
rm -f models/qwen2.5-1.5b-instruct-q4_k_m.gguf
curl -L -o models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
```
Re-verify with `sha256sum models/qwen2.5-1.5b-instruct-q4_k_m.gguf`. Expected: `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.
