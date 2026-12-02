import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
venv_site = ROOT / ".venv" / "Lib" / "site-packages"
if sys.platform == "win32" and venv_site.exists():
    sys.path.insert(0, str(venv_site))
sys.path.insert(0, str(ROOT))

# Centralized marker classification so CI can cleanly separate isolated tests
# from production-corpus, live-server, or GGUF-dependent tests without modifying
# or weakening any existing test assertions.
FILE_MARKERS: dict[str, tuple[str, ...]] = {
    "tests/test_ci_config_and_dvc.py": ("unit",),
    "tests/test_generation.py": ("unit",),
    "tests/test_llama_cpp_generation.py": ("unit",),
    "tests/test_langsmith_tracer.py": ("unit",),
    "tests/test_grafana_dashboard_compatibility.py": ("unit",),
    "tests/test_dpdp_governance.py": ("dpdp", "backend_integration"),
    "tests/test_river_drift.py": ("river_drift", "backend_integration"),
    "tests/test_section_e_and_river_audit.py": ("river_drift", "backend_integration"),
    "tests/test_mlflow_tracking.py": ("mlflow",),
    "tests/evaluation/test_deepeval_integration.py": ("ml_validation",),
    "tests/test_ml_validation_suite.py": ("ml_validation", "retrieval_integration"),
    # Production-corpus / live-service suites (excluded from clean GitHub CI runners)
    "tests/test_api_endpoints.py": ("rag_benchmark",),
    "tests/test_streamlit_integration.py": ("rag_benchmark",),
    "tests/test_embeddings.py": ("rag_benchmark",),
    "tests/test_chunking.py": ("rag_benchmark",),
    "tests/test_cleaning.py": ("rag_benchmark",),
    "tests/test_ingestion.py": ("rag_benchmark",),
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        try:
            rel = str(Path(str(item.fspath)).resolve().relative_to(ROOT)).replace("\\", "/")
        except ValueError:
            continue

        if rel in FILE_MARKERS:
            for mark_name in FILE_MARKERS[rel]:
                item.add_marker(getattr(pytest.mark, mark_name))
        elif rel == "tests/test_retrieval.py":
            if item.name == "test_hybrid_retriever_pipeline":
                item.add_marker(pytest.mark.rag_benchmark)
            else:
                item.add_marker(pytest.mark.unit)
                item.add_marker(pytest.mark.retrieval_integration)
        elif rel == "tests/test_benchmark_and_drift.py":
            # Tests 01-03, 05, 13 validate committed benchmark/Grafana artifacts;
            # remaining tests require gitignored campus_chunks.jsonl or generated results/.
            if item.name in {
                "test_01_benchmark_contains_exactly_40_questions",
                "test_02_no_duplicate_questions_or_ids",
                "test_03_all_required_fields_present_and_non_empty",
                "test_05_csv_and_json_datasets_are_consistent",
                "test_13_grafana_dashboard_json_valid_and_has_updated_sections",
            }:
                item.add_marker(pytest.mark.unit)
            else:
                item.add_marker(pytest.mark.rag_benchmark)
