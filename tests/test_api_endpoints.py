"""Test suite for FastAPI endpoints and RAG API integration."""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.generation.generator import MockLLMClient, LLMAnswerGenerator
import src.api.app as app_instance


@pytest.fixture
def client():
    # Use mock generator during fast API unit tests to avoid CPU loading overhead during CI
    mock_gen = LLMAnswerGenerator(
        provider="mock",
        mock_client=MockLLMClient(),
    )
    original_gen = getattr(app_instance, "_generator", None)
    app_instance._generator = mock_gen
    yield TestClient(app)
    app_instance._generator = original_gen
    # Ensure retriever client is closed so file lock is released
    if getattr(app_instance, "_retriever", None):
        try:
            app_instance._retriever.vector_store.close()
        except Exception:
            pass
        app_instance._retriever = None


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "model_loaded" in data
    assert "qdrant_points" in data
    assert data["collection_name"] == "rvce_campus_knowledge"
    assert data["qdrant_points"] > 0


def test_query_endpoint_success(client):
    payload = {
        "query": "What are the job roles and CTC for Microsoft in 2027 placement offers?",
        "top_k": 3,
        "alpha": 0.5,
    }
    response = client.post("/query", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == payload["query"]
    assert "answer" in data
    assert data["is_grounded"] is True
    assert data["retrieved_chunk_count"] > 0
    assert len(data["retrieved_doc_ids"]) > 0
    assert data["latency_seconds"] > 0.0


def test_query_endpoint_validation_error(client):
    # Query too short (< 2 characters)
    response = client.post("/query", json={"query": "a", "top_k": 5})
    assert response.status_code == 422
