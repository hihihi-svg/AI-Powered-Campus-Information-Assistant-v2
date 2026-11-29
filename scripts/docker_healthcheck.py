"""Comprehensive automated health and pipeline verification script for Docker deployment."""

import json
import sys
import time
import requests

BACKEND_URL = "http://127.0.0.1:8000"
MLFLOW_URL = "http://127.0.0.1:5000"

def test_backend_health():
    print("\n--- 1. Testing Backend /health Endpoint ---")
    try:
        res = requests.get(f"{BACKEND_URL}/health", timeout=10)
        print(f"Status Code: {res.status_code}")
        data = res.json()
        print(f"Response: {json.dumps(data, indent=2)}")
        assert res.status_code == 200, f"Expected 200, got {res.status_code}"
        assert data.get("status") == "healthy", f"Expected status healthy, got {data.get('status')}"
        assert data.get("model_loaded") is True, "Model not loaded!"
        assert data.get("qdrant_points", 0) > 0, f"Qdrant points empty! ({data.get('qdrant_points')})"
        print(" Backend /health PASSED")
        return data
    except Exception as e:
        print(f" Backend /health FAILED: {e}")
        return None

def test_mlflow_health():
    print("\n--- 2. Testing MLflow UI Endpoint ---")
    try:
        res = requests.get(f"{MLFLOW_URL}/", timeout=10)
        print(f"Status Code: {res.status_code}")
        assert res.status_code == 200, f"Expected 200, got {res.status_code}"
        print(" MLflow UI PASSED")
        return True
    except Exception as e:
        print(f" MLflow UI FAILED: {e}")
        return False

def test_query_pipeline(query_text: str):
    print(f"\n--- 3. Testing POST /query with: '{query_text}' ---")
    payload = {"query": query_text, "top_k": 3}
    t0 = time.time()
    try:
        res = requests.post(f"{BACKEND_URL}/query", json=payload, timeout=120)
        latency = round(time.time() - t0, 2)
        print(f"Status Code: {res.status_code} in {latency}s")
        data = res.json()
        print(f"Answer:\n{data.get('answer')}")
        print(f"Grounded: {data.get('is_grounded')}")
        print(f"Citations: {data.get('citations')}")
        print(f"Verified Citations: {data.get('verified_citations')}")
        assert res.status_code == 200, f"Expected 200, got {res.status_code}"
        assert len(data.get("answer", "")) > 10, "Empty answer received!"
        print(" POST /query PASSED")
        return data
    except Exception as e:
        print(f" POST /query FAILED: {e}")
        return None

if __name__ == "__main__":
    b_health = test_backend_health()
    m_health = test_mlflow_health()
    if not b_health or not m_health:
        print("\n Aborting query test due to health check failures.")
        sys.exit(1)

    q_res = test_query_pipeline("Who is the principal of RVCE?")
    if not q_res:
        sys.exit(1)

    print("\n ALL DOCKER DEPLOYMENT TESTS PASSED SUCCESSFULLY!")
