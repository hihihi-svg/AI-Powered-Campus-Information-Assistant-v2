"""Dedicated Ollama (gemma3:1b) DeepEval integration for RVCE Campus Information Assistant V2."""

from deep_eval.ollama_judge import OllamaDeepEvalJudge, verify_ollama_model

__all__ = ["OllamaDeepEvalJudge", "verify_ollama_model"]
