"""Real LLM integration smoke test using synthetic campus evidence.

STRICT CONSTRAINTS:
- No real or private student data/emails/attachments are sent externally.
- Tokens are loaded via python-dotenv and environment variables.
- The token is NEVER printed, logged, or exposed in output.
- Verifies Hugging Face Serverless Router interaction, latency, and citation grounding.
"""

import json
import logging
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.generation.generator import LLMAnswerGenerator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("smoke_test_real_llm")


def run_smoke_test():
    token = (
        os.getenv("HF_TOKEN")
        or os.getenv("HUGGINGFACEHUB_API_TOKEN")
        or os.getenv("HUGGINGFACE_API_KEY")
    )
    if not token:
        logger.error("No Hugging Face token detected in environment or .env file.")
        sys.exit(1)

    logger.info("Token successfully detected from environment (length: %d chars).", len(token))

    # Synthetic campus evidence: strictly zero private/personal data
    synthetic_chunks = [
        {
            "chunk_id": "syn_chk_circ_01",
            "document_id": "syn_doc_circular_2026",
            "source_type": "official_circular",
            "content": (
                "RV College of Engineering - Controller of Examinations Notification:\n"
                "The Autonomous Even Semester End Examinations (SEE) for B.E. programs "
                "commence on December 15, 2026. The minimum required attendance is 75% in each course."
            ),
        }
    ]

    query = "When do RVCE even semester end examinations commence according to the circular?"

    logger.info("Initializing LLMAnswerGenerator with provider='huggingface'...")
    generator = LLMAnswerGenerator(
        provider="huggingface",
        model_name="meta-llama/Llama-3.1-8B-Instruct",
    )

    logger.info("Executing generation with synthetic evidence...")
    result = generator.generate_answer(query=query, retrieved_chunks=synthetic_chunks)

    meta = result.get("generation_metadata", {})
    logger.info("Generation Call Completed:")
    logger.info(" - Provider: %s", meta.get("provider"))
    logger.info(" - Model: %s", meta.get("model"))
    logger.info(" - Status: %s", meta.get("status"))
    logger.info(" - Status Code: %s", meta.get("status_code"))
    logger.info(" - Latency: %s s", meta.get("latency_seconds"))
    if meta.get("fallback_used"):
        logger.info(" - Fallback Used: %s (%s)", meta.get("fallback_used"), meta.get("fallback_provider"))
        logger.info(" - Diagnostics: %s", meta.get("error_message"))

    logger.info("\nGenerated Answer Preview:\n%s\n", result["answer"][:300])
    logger.info("Extracted Citations: %s", result["citations"])
    logger.info("Citation Precision: %s", result["citation_validation"]["precision"])
    logger.info("Is Grounded: %s", result["is_grounded"])
    logger.info("Has Insufficient Evidence: %s", result["has_insufficient_evidence"])

    # Save smoke test result artifact
    out_dir = Path("data/reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "real_llm_smoke_test_result.json"
    with open(out_file, "w", encoding="utf-8") as f:
        # Sanitize any accidental sensitive keys before writing
        clean_result = {k: v for k, v in result.items() if "token" not in k.lower() and "key" not in k.lower()}
        json.dump(clean_result, f, indent=2)

    logger.info("Smoke test summary saved to %s", out_file)
    return result


if __name__ == "__main__":
    run_smoke_test()
