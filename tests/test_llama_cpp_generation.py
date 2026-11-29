"""Quality and regression test suite for llama.cpp generation integration.

Covers all 10 mandated requirements:
1. Basic factual question
2. Multi-document question
3. Placement-related question
4. Company and role-specific question
5. Missing-information question
6. Citation correctness
7. Hallucination resistance
8. Long-context question
9. Empty or malformed model output
10. Model-loading failure

Maintains test independence from heavy local weights using test doubles/mocks.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.generation.generator import LLMAnswerGenerator, MockLLMClient
from src.generation.providers.llama_cpp_provider import LlamaCppProvider


# 1. Basic factual question
def test_basic_factual_question():
    mock_client = MockLLMClient(canned_responses={
        "When was RVCE established?": (
            "Direct Answer:\n"
            "RV College of Engineering was established in 1963 [doc_rvce_history_01].\n\n"
            "Source References:\n- [doc_rvce_history_01]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [{
        "chunk_id": "chk_hist_01",
        "document_id": "doc_rvce_history_01",
        "content": "RV College of Engineering was established in 1963.",
        "source_type": "official_website"
    }]
    res = gen.generate_answer("When was RVCE established?", evidence)
    assert "1963" in res["answer"]
    assert "doc_rvce_history_01" in res["citations"]
    assert res["is_grounded"] is True
    assert res["citation_validation"]["precision"] == 1.0


# 2. Multi-document question
def test_multi_document_question():
    mock_client = MockLLMClient(canned_responses={
        "What are the B.E. admission paths?": (
            "Direct Answer:\n"
            "Admission is conducted via KCET [doc_adm_kcet] and COMEDK [doc_adm_comedk].\n\n"
            "Source References:\n- [doc_adm_kcet]\n- [doc_adm_comedk]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [
        {"chunk_id": "c1", "document_id": "doc_adm_kcet", "content": "KCET quota seats.", "source_type": "website"},
        {"chunk_id": "c2", "document_id": "doc_adm_comedk", "content": "COMEDK quota seats.", "source_type": "website"}
    ]
    res = gen.generate_answer("What are the B.E. admission paths?", evidence)
    assert "doc_adm_kcet" in res["citations"]
    assert "doc_adm_comedk" in res["citations"]
    assert res["is_grounded"] is True
    assert len(res["citation_validation"]["verified_citations"]) == 2


# 3. Placement-related question
def test_placement_related_question():
    mock_client = MockLLMClient(canned_responses={
        "What was the highest package?": (
            "Direct Answer:\n"
            "The highest offer recorded was 51 LPA by Microsoft [doc_offer_msft_01].\n\n"
            "Source References:\n- [doc_offer_msft_01]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [{
        "chunk_id": "chk_msft",
        "document_id": "doc_offer_msft_01",
        "content": "Microsoft offered 51 LPA CTC for Software Engineer roles.",
        "source_type": "placement_offer"
    }]
    res = gen.generate_answer("What was the highest package?", evidence)
    assert "51 LPA" in res["answer"]
    assert "doc_offer_msft_01" in res["citations"]
    assert res["is_grounded"] is True


# 4. Company and role-specific question (LMPP attribution)
def test_company_role_specific_question():
    mock_client = MockLLMClient(canned_responses={
        "How to prepare for Goldman Sachs technical round?": (
            "Direct Answer:\n"
            "According to third-party student placement preparation records (LMPP) [doc_lmpp_gs],\n"
            "candidates should focus on Dynamic Programming and Probability puzzles.\n\n"
            "Source References:\n- [doc_lmpp_gs]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [{
        "chunk_id": "chk_gs",
        "document_id": "doc_lmpp_gs",
        "content": "Goldman Sachs interview experience: DP and probability.",
        "source_type": "placement_prep_company"
    }]
    res = gen.generate_answer("How to prepare for Goldman Sachs technical round?", evidence)
    assert "LMPP" in res["answer"]
    assert "doc_lmpp_gs" in res["citations"]
    assert res["is_grounded"] is True


# 5. Missing-information question (Refusal check)
def test_missing_information_question():
    gen = LLMAnswerGenerator(mock_client=MockLLMClient())
    res = gen.generate_answer("What is the hostel mess fee for 2011?", retrieved_chunks=[])
    assert res["has_insufficient_evidence"] is True
    assert res["is_grounded"] is True
    assert "do not contain sufficient information" in res["answer"].lower()


# 6. Citation correctness (100% precision)
def test_citation_correctness():
    mock_client = MockLLMClient(canned_responses={
        "What is the grading policy?": (
            "Direct Answer:\n"
            "Passing grade requires 40% in SEE [doc_reg_2026].\n\n"
            "Source References:\n- [doc_reg_2026]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [{
        "chunk_id": "chk_reg_1",
        "document_id": "doc_reg_2026",
        "content": "SEE passing threshold is 40%.",
        "source_type": "academic_regulations"
    }]
    res = gen.generate_answer("What is the grading policy?", evidence)
    val = res["citation_validation"]
    assert val["precision"] == 1.0
    assert len(val["unverified_citations"]) == 0
    assert "doc_reg_2026" in val["verified_citations"]


# 7. Hallucination resistance (Detecting ungrounded IDs)
def test_hallucination_resistance():
    mock_client = MockLLMClient(canned_responses={
        "What is the cutoff for CSE?": (
            "Direct Answer:\n"
            "The cutoff was rank 250 according to [doc_fake_source_999].\n\n"
            "Source References:\n- [doc_fake_source_999]"
        )
    })
    gen = LLMAnswerGenerator(mock_client=mock_client)
    evidence = [{
        "chunk_id": "chk_real_cse",
        "document_id": "doc_real_cse",
        "content": "Cutoffs vary annually.",
        "source_type": "admissions"
    }]
    res = gen.generate_answer("What is the cutoff for CSE?", evidence)
    assert res["is_grounded"] is False
    assert "doc_fake_source_999" in res["citation_validation"]["unverified_citations"]


# 8. Long-context question
def test_long_context_question():
    mock_client = MockLLMClient()
    gen = LLMAnswerGenerator(mock_client=mock_client)
    # Assemble 20 chunks of synthetic evidence
    evidence = [
        {
            "chunk_id": f"chk_{i:03d}",
            "document_id": f"doc_{i:03d}",
            "content": f"Section {i} detailing departmental lab infrastructure and equipment specs.",
            "source_type": "official_circular"
        }
        for i in range(20)
    ]
    res = gen.generate_answer("Summarize lab infrastructure across all departments", evidence)
    assert res["is_grounded"] is True
    assert len(res["citations"]) > 0


# 9. Empty or malformed model output handling
def test_empty_or_malformed_model_output(monkeypatch):
    provider = LlamaCppProvider(lazy_load=True)

    fake_instance = MagicMock()
    # Simulate empty choices list from llama.cpp runtime
    fake_instance.create_chat_completion.return_value = {"choices": []}
    provider._llm = fake_instance

    res = provider.generate("System prompt", "User query")
    assert res["status"] == "malformed_output"
    assert "empty choices" in res["error_message"].lower()

    # Verify generator falls back gracefully without crashing
    gen = LLMAnswerGenerator(provider="llama_cpp")
    gen.llama_cpp_provider = provider
    answer_res = gen.generate_answer(
        "Query",
        [{"chunk_id": "c1", "document_id": "doc1", "content": "Text"}]
    )
    assert answer_res["is_grounded"] is True
    assert answer_res["generation_metadata"]["fallback_used"] is True


# 10. Model-loading failure handling
def test_model_loading_failure():
    # Pass non-existent model path to test failure containment
    provider = LlamaCppProvider(model_path="models/non_existent_model_file.gguf", lazy_load=True)
    res = provider.generate("System", "User")
    assert res["status"] == "load_failed"
    assert "not found" in res["error_message"].lower()

    # Generator should fallback to mock client cleanly
    gen = LLMAnswerGenerator(
        provider="llama_cpp",
        model_path="models/non_existent_model_file.gguf"
    )
    res = gen.generate_answer(
        "What is RVCE?",
        [{"chunk_id": "c1", "document_id": "doc1", "content": "RVCE is in Bengaluru."}]
    )
    assert res["is_grounded"] is True
    assert res["generation_metadata"]["fallback_used"] is True
