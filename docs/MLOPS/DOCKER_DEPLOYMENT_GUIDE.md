# Docker Deployment & Operations Guide
**Project:** RVCE Campus Information Assistant  
**Audience:** Developers, DevOps Engineers, and MLOps Operators

---

## 1. Quick Start

### 1.1 Prerequisites
- Docker Desktop (with WSL2 Linux engine enabled on Windows)
- Minimum 8 GB free RAM (16 GB recommended)
- Minimum 10 GB free disk space

### 1.2 Start Services
Run the following command from the project root:
```bash
docker compose up -d --build
```
Or use the convenience script on Windows:
```cmd
scripts\docker_start.bat
```

### 1.3 Service URLs
- **Chatbot UI & API**: [http://localhost:8000](http://localhost:8000)
- **Interactive OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)
- **MLflow Tracking Dashboard**: [http://localhost:5000](http://localhost:5000)

---

## 2. Verifying Deployment Health

### 2.1 Automated Health Check
Run the automated verification script:
```bash
python scripts/docker_healthcheck.py
```
Expected output:
```text
--- 1. Testing Backend /health Endpoint ---
Status Code: 200
Response: {
  "status": "healthy",
  "model_loaded": true,
  "model_path": "models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
  "qdrant_points": 10009,
  "collection_name": "rvce_campus_knowledge"
}
Backend /health PASSED

--- 2. Testing MLflow UI Endpoint ---
Status Code: 200
MLflow UI PASSED

--- 3. Testing POST /query with: 'Who is the principal of RVCE?' ---
Status Code: 200 in 12.4s
Answer: The Principal of RVCE is Dr. K.N. Subramanya...
Grounded: True
POST /query PASSED

ALL DOCKER DEPLOYMENT TESTS PASSED SUCCESSFULLY!
```

### 2.2 Manual cURL Testing
Test health endpoint:
```bash
curl http://localhost:8000/health
```

Test query execution:
```bash
curl -X POST http://localhost:8000/query \
     -H "Content-Type: application/json" \
     -d '{"query": "Who is the principal of RVCE?", "top_k": 5}'
```

---

## 3. Operational Management

### 3.1 Viewing Container Logs
Stream real-time backend logs:
```bash
docker compose logs -f backend
```
Stream real-time MLflow logs:
```bash
docker compose logs -f mlflow
```

### 3.2 Stopping Containers
Stop containers while preserving all data volumes:
```bash
docker compose down
```
Or use:
```cmd
scripts\docker_stop.bat
```

### 3.3 Restarting Containers
```bash
docker compose restart
```

---

## 4. Troubleshooting

### Problem: Port 8000 or 5000 is already in use
**Cause**: A previous container or host process is running on the port.  
**Resolution**:
```bash
# Check running containers
docker ps -a
# Remove conflicting container
docker rm -f <container_id_or_name>
```

### Problem: Health check returns "degraded" or points = 0
**Cause**: The bind mount to `./data/vector_store/qdrant` is missing or inaccessible.  
**Resolution**: Ensure `data/vector_store/qdrant` exists on host and has read/write permissions.

### Problem: HTTP 500 on concurrent queries
**Cause**: Multiple Uvicorn workers attempting to lock embedded Qdrant.  
**Resolution**: Ensure Uvicorn is invoked with `--workers 1` in `Dockerfile`.
