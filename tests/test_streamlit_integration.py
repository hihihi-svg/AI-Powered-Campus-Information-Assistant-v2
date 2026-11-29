"""Automated integration test suite for Streamlit frontend and backend bridge."""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit_app

class TestStreamlitIntegration(unittest.TestCase):

    def test_01_health_check_via_backend(self):
        """Verify that Streamlit client inspects FastAPI backend health accurately."""
        health = streamlit_app.check_system_health()
        print("\n[Streamlit Health Check]:", health)
        self.assertIn(health.get("status"), ["healthy", "degraded"])
        self.assertIn("mode", health)
        self.assertGreater(health.get("qdrant_points", 0), 0)

    def test_02_empty_query_handling(self):
        """Verify that empty queries return immediate graceful feedback."""
        res = streamlit_app.execute_query("", top_k=3)
        self.assertIn("valid question", res["answer"])
        self.assertEqual(res["retrieved_chunk_count"], 0)

    def test_03_query_execution_via_backend(self):
        """Verify end-to-end question answering via Streamlit backend client."""
        query = "Who is the principal of RVCE?"
        res = streamlit_app.execute_query(query, top_k=3)
        print("\n[Streamlit Query Result]:")
        print("Answer:", res.get("answer"))
        print("Citations:", res.get("citations"))
        print("Doc IDs:", res.get("retrieved_doc_ids"))
        self.assertEqual(res.get("query"), query)
        self.assertGreater(len(res.get("answer", "")), 15)
        self.assertIn("Subramanya", res.get("answer", ""))
        self.assertGreaterEqual(res.get("retrieved_chunk_count", 0), 1)

    def test_04_unreachable_backend_error_handling(self):
        """Verify graceful error reporting when backend is offline."""
        orig_url = streamlit_app.BACKEND_URL
        try:
            streamlit_app.BACKEND_URL = "http://127.0.0.1:9999"
            res = streamlit_app.execute_query("test query", top_k=3)
            self.assertIn("Connection Error", res.get("answer", ""))
            self.assertIn("error", res)
        finally:
            streamlit_app.BACKEND_URL = orig_url

if __name__ == "__main__":
    unittest.main()
