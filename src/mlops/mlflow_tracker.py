"""MLflow Experiment Tracking and MLOps Infrastructure for RVCE Campus Information Assistant.

Provides production experiment tracking for:
1. RVCE_Data_Processing: Tracking actual cleaning, normalization, deduplication, and chunking.
2. RVCE_Embedding_Experiments: FastEmbed BAAI/bge-small-en-v1.5 benchmarks, dimensionalities, and SQLite cache efficiency.
3. RVCE_Retrieval_Experiments: Dense, BM25, and Hybrid RRF retrieval comparisons over standardized benchmark queries.
4. RVCE_Generation_Experiments: Local Qwen2.5-1.5B GGUF inference, claim-level grounding verification, and citation precision.

Strict privacy & provenance controls:
- Automatically sanitizes PII (emails, phone numbers, USNs).
- Every run tags its provenance ('genuine', 'reconstruction', 'unverified').
- Hashes prompts and templates instead of storing raw sensitive text.
- Fails gracefully: MLflow failures never disrupt primary API or pipeline operations.
"""

from __future__ import annotations

import os
import re
import json
import time
import hashlib
import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from contextlib import contextmanager

import yaml

# Required for MLflow 3.x compatibility with local file store and clean logging
os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

logger = logging.getLogger("rvce_mlflow")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Standard Experiment names
EXP_DATA_PROCESSING = "RVCE_Data_Processing"
EXP_EMBEDDING = "RVCE_Embedding_Experiments"
EXP_RETRIEVAL = "RVCE_Retrieval_Experiments"
EXP_GENERATION = "RVCE_Generation_Experiments"

ALL_EXPERIMENTS = [
    EXP_DATA_PROCESSING,
    EXP_EMBEDDING,
    EXP_RETRIEVAL,
    EXP_GENERATION,
]


class PrivacySanitizer:
    """Sanitizes text and metadata to prevent sensitive PII leakage into MLflow."""

    EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
    PHONE_PATTERN = re.compile(r"(\+?91[\-\s]?)?[6-9]\d{9}")
    USN_PATTERN = re.compile(r"1RV\d{2}[A-Za-z]{2}\d{3}", re.IGNORECASE)

    @classmethod
    def sanitize_text(cls, text: Optional[str]) -> str:
        """Redacts emails, phone numbers, and student USNs from text."""
        if not text:
            return ""
        s = str(text)
        s = cls.EMAIL_PATTERN.sub("[REDACTED_EMAIL]", s)
        s = cls.PHONE_PATTERN.sub("[REDACTED_PHONE]", s)
        s = cls.USN_PATTERN.sub("[REDACTED_USN]", s)
        return s

    @classmethod
    def hash_text(cls, text: Optional[str]) -> str:
        """Computes SHA-256 hash of text for privacy-preserving versioning."""
        if not text:
            return "empty_hash"
        return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16]

    @classmethod
    def sanitize_dict(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively sanitizes values in a dictionary."""
        sanitized = {}
        for k, v in data.items():
            if isinstance(v, str):
                sanitized[k] = cls.sanitize_text(v)
            elif isinstance(v, dict):
                sanitized[k] = cls.sanitize_dict(v)
            elif isinstance(v, list):
                sanitized[k] = [
                    cls.sanitize_dict(item) if isinstance(item, dict)
                    else (cls.sanitize_text(item) if isinstance(item, str) else item)
                    for item in v
                ]
            else:
                sanitized[k] = v
        return sanitized


class MLflowTracker:
    """Production MLflow tracker for the RVCE Campus Information Assistant."""

    def __init__(
        self,
        tracking_uri: Optional[str] = None,
        enabled: Optional[bool] = None,
        root_dir: Optional[Path] = None,
    ):
        self.root_dir = root_dir or Path(__file__).resolve().parent.parent.parent
        
        # Determine tracking enabled
        if enabled is not None:
            self.enabled = enabled
        else:
            env_val = os.getenv("MLFLOW_TRACKING_ENABLED", "true").lower()
            self.enabled = env_val in ("true", "1", "yes")

        # Determine tracking URI
        default_uri = str((self.root_dir / "mlruns").resolve())
        raw_uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", default_uri)
        if raw_uri.startswith("./") or raw_uri.startswith(".\\"):
            self.tracking_uri = str((self.root_dir / raw_uri).resolve())
        else:
            self.tracking_uri = raw_uri

        self._mlflow = None
        self._initialized = False

        if self.enabled:
            self._init_mlflow()

    def _init_mlflow(self) -> bool:
        """Safely imports and initializes MLflow tracking."""
        if self._initialized:
            return True
        try:
            import mlflow
            self._mlflow = mlflow
            self._mlflow.set_tracking_uri(self.tracking_uri)
            
            # Ensure tracking directory exists if local file store
            if not self.tracking_uri.startswith("http"):
                os.makedirs(self.tracking_uri, exist_ok=True)
                
            self._initialized = True
            return True
        except Exception as e:
            logger.warning("Failed to initialize MLflow (disabling tracking): %s", e)
            self.enabled = False
            self._initialized = False
            return False

    def get_or_create_experiment(self, experiment_name: str) -> Optional[str]:
        """Retrieves or creates an experiment by name, returning its ID."""
        if not self.enabled or not self._init_mlflow():
            return None
        try:
            exp = self._mlflow.get_experiment_by_name(experiment_name)
            if exp is not None:
                return exp.experiment_id
            return self._mlflow.create_experiment(
                name=experiment_name,
                tags={
                    "project": "rvce-campus-assistant",
                    "domain": "higher-education-rag",
                    "system": "hybrid-qdrant-bm25-gguf",
                },
            )
        except Exception as e:
            logger.warning("Error getting/creating experiment '%s': %s", experiment_name, e)
            return None

    def initialize_all_experiments(self) -> Dict[str, Optional[str]]:
        """Ensures all 4 primary RVCE experiments exist in the tracking store."""
        results = {}
        for exp_name in ALL_EXPERIMENTS:
            results[exp_name] = self.get_or_create_experiment(exp_name)
        return results

    # ==========================================
    # Git & DVC Metadata Helpers
    # ==========================================

    def get_git_commit(self) -> str:
        """Returns current Git commit SHA or 'uncommitted'."""
        try:
            res = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return "unknown"

    def get_git_branch(self) -> str:
        """Returns current Git branch name."""
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return "unknown"

    def get_dvc_stage_info(self) -> Dict[str, Any]:
        """Parses dvc.lock to extract dataset hashes and stage outputs."""
        lock_file = self.root_dir / "dvc.lock"
        info = {
            "canonical_hash": "unknown",
            "chunks_hash": "unknown",
            "stages_tracked": [],
        }
        if not lock_file.exists():
            return info

        try:
            with open(lock_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            stages = data.get("stages", {})
            info["stages_tracked"] = list(stages.keys())

            # Canonical dataset hash
            if "normalize" in stages:
                outs = stages["normalize"].get("outs", [])
                for o in outs:
                    if "campus_knowledge.jsonl" in o.get("path", ""):
                        info["canonical_hash"] = o.get("md5", "unknown")

            # Chunks dataset hash
            if "chunk" in stages:
                outs = stages["chunk"].get("outs", [])
                for o in outs:
                    if "campus_chunks.jsonl" in o.get("path", ""):
                        info["chunks_hash"] = o.get("md5", "unknown")
        except Exception as e:
            logger.warning("Error reading dvc.lock: %s", e)
        return info

    def get_pipeline_params(self, section: Optional[str] = None) -> Dict[str, Any]:
        """Reads configuration parameters from params.yaml."""
        params_file = self.root_dir / "params.yaml"
        if not params_file.exists():
            return {}
        try:
            with open(params_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            if section:
                return data.get(section, {})
            return data
        except Exception as e:
            logger.warning("Error reading params.yaml: %s", e)
            return {}

    # ==========================================
    # Safe Logging Engine
    # ==========================================

    @contextmanager
    def track_run(
        self,
        experiment_name: str,
        run_name: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
    ):
        """Context manager for an MLflow run with automatic error handling."""
        if not self.enabled or not self._init_mlflow():
            yield None
            return

        exp_id = self.get_or_create_experiment(experiment_name)
        active_run = None
        try:
            run_tags = {
                "git_commit": self.get_git_commit()[:8],
                "git_branch": self.get_git_branch(),
                "execution_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "hostname": os.getenv("COMPUTERNAME", "localhost"),
            }
            if tags:
                run_tags.update({k: str(v) for k, v in tags.items()})

            active_run = self._mlflow.start_run(
                experiment_id=exp_id,
                run_name=run_name,
                tags=run_tags,
            )
            yield active_run
        except Exception as e:
            logger.warning("Error in MLflow run context '%s': %s", run_name, e)
            yield None
        finally:
            if active_run:
                try:
                    self._mlflow.end_run()
                except Exception as e:
                    logger.warning("Error ending MLflow run: %s", e)

    def _safe_log(
        self,
        experiment_name: str,
        run_name: Optional[str],
        params: Dict[str, Any],
        metrics: Dict[str, Union[int, float]],
        tags: Optional[Dict[str, str]] = None,
        artifacts: Optional[Dict[str, Union[str, Path, Dict, List]]] = None,
    ) -> Optional[str]:
        """Executes a single tracked run safely, logging params, metrics, and artifacts."""
        if not self.enabled or not self._init_mlflow():
            return None

        try:
            with self.track_run(experiment_name, run_name=run_name, tags=tags) as run:
                if run is None:
                    return None

                # Log sanitized parameters
                sanitized_params = PrivacySanitizer.sanitize_dict(params)
                for k, v in sanitized_params.items():
                    val_str = str(v)
                    if len(val_str) > 250:
                        val_str = val_str[:247] + "..."
                    self._mlflow.log_param(k, val_str)

                # Log numeric metrics
                for k, v in metrics.items():
                    if isinstance(v, (int, float)):
                        self._mlflow.log_metric(k, float(v))

                # Log artifacts
                if artifacts:
                    for art_name, art_val in artifacts.items():
                        if isinstance(art_val, (str, Path)):
                            p = Path(art_val)
                            if p.exists() and p.is_file():
                                self._mlflow.log_artifact(str(p))
                        elif isinstance(art_val, (dict, list)):
                            temp_dir = self.root_dir / "data" / "evaluation" / "mlflow" / run.info.run_id
                            temp_dir.mkdir(parents=True, exist_ok=True)
                            fname = f"{art_name}.json" if not art_name.endswith((".json", ".md", ".txt")) else art_name
                            temp_path = temp_dir / fname
                            with open(temp_path, "w", encoding="utf-8") as f:
                                json.dump(art_val, f, indent=2)
                            self._mlflow.log_artifact(str(temp_path))

                return run.info.run_id
        except Exception as e:
            logger.warning("Failed to log MLflow run '%s': %s", run_name, e)
            return None

    # ==========================================
    # 1. Data Processing Experiments
    # ==========================================

    def log_data_processing_experiment(
        self,
        stage: str,  # 'cleaning', 'normalization', 'chunking', 'deduplication'
        input_dataset_id: str,
        input_hash: str,
        output_hash: str,
        record_counts: Dict[str, int],
        duration_seconds: float,
        config: Optional[Dict[str, Any]] = None,
        extra_metrics: Optional[Dict[str, float]] = None,
        artifacts: Optional[Dict[str, Any]] = None,
        provenance: str = "genuine",
        run_name: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Logs dataset preprocessing operation (cleaning, normalization, deduplication, chunking)."""
        dvc_info = self.get_dvc_stage_info()
        run_params = {
            "stage": stage,
            "input_dataset_id": input_dataset_id,
            "input_hash": input_hash,
            "output_hash": output_hash,
            "git_commit": self.get_git_commit()[:8],
            "dvc_canonical_hash": dvc_info.get("canonical_hash", "unknown"),
            "dvc_chunks_hash": dvc_info.get("chunks_hash", "unknown"),
        }
        if config:
            for ck, cv in config.items():
                run_params[f"config_{ck}"] = cv

        run_metrics = {
            "duration_seconds": round(duration_seconds, 3),
            "input_record_count": record_counts.get("input", 0),
            "output_record_count": record_counts.get("output", 0),
            "invalid_record_count": record_counts.get("invalid", 0),
            "duplicate_record_count": record_counts.get("duplicates", 0),
            "records_removed": record_counts.get("removed", 0),
            "chunks_generated": record_counts.get("chunks", 0),
            "processing_failure_count": record_counts.get("failures", 0),
        }
        if extra_metrics:
            run_metrics.update(extra_metrics)

        run_tags = {
            "component": "data_processing",
            "stage": stage,
            "provenance": provenance,
            "run_purpose": f"{stage}_execution",
        }
        if tags:
            run_tags.update(tags)

        # Standard artifacts
        run_artifacts = artifacts or {}
        if config and "configuration" not in run_artifacts:
            run_artifacts["configuration"] = config
        if "metrics_summary" not in run_artifacts:
            run_artifacts["metrics_summary"] = run_metrics

        name = run_name or f"{stage}_{time.strftime('%Y%m%d')}"
        return self._safe_log(
            experiment_name=EXP_DATA_PROCESSING,
            run_name=name,
            params=run_params,
            metrics=run_metrics,
            tags=run_tags,
            artifacts=run_artifacts,
        )

    # ==========================================
    # 2. Embedding Experiments
    # ==========================================

    def log_embedding_experiment(
        self,
        model_name: str,
        dimensions: int,
        batch_size: int,
        device: str = "cpu",
        cache_enabled: bool = True,
        chunks_processed: int = 0,
        matrix_shape: Optional[Tuple[int, int]] = None,
        matrix_checksum: Optional[str] = None,
        metrics: Optional[Dict[str, float]] = None,
        extra_params: Optional[Dict[str, Any]] = None,
        artifacts: Optional[Dict[str, Any]] = None,
        provenance: str = "genuine",
        tags: Optional[Dict[str, str]] = None,
        run_name: Optional[str] = None,
    ) -> Optional[str]:
        """Logs real embedding benchmark and configuration experiment."""
        dvc_info = self.get_dvc_stage_info()
        run_params = {
            "model_name": model_name,
            "dimensions": dimensions,
            "batch_size": batch_size,
            "device": device,
            "cache_enabled": cache_enabled,
            "chunks_processed": chunks_processed,
            "matrix_shape": str(matrix_shape) if matrix_shape else "none",
            "matrix_checksum": matrix_checksum or "none",
            "dvc_canonical_hash": dvc_info.get("canonical_hash", "unknown"),
        }
        if extra_params:
            run_params.update(extra_params)

        run_metrics = metrics or {}
        run_tags = {
            "component": "embedding",
            "model_family": model_name.split("/")[0] if "/" in model_name else model_name,
            "provenance": provenance,
            "run_purpose": "embedding_benchmark",
        }
        if tags:
            run_tags.update(tags)

        run_artifacts = artifacts or {}
        if "metrics_summary" not in run_artifacts:
            run_artifacts["metrics_summary"] = run_metrics

        name = run_name or f"embedding_{model_name.split('/')[-1]}_{dimensions}d"
        return self._safe_log(
            experiment_name=EXP_EMBEDDING,
            run_name=name,
            params=run_params,
            metrics=run_metrics,
            tags=run_tags,
            artifacts=run_artifacts,
        )

    # ==========================================
    # 3. Retrieval Experiments
    # ==========================================

    def log_retrieval_experiment(
        self,
        retriever_type: str,  # 'dense_only', 'bm25_only', 'hybrid_rrf'
        top_k: int,
        dense_weight: float = 0.5,
        sparse_weight: float = 0.5,
        rrf_k: int = 60,
        similarity_threshold: Optional[float] = None,
        metrics: Optional[Dict[str, float]] = None,
        evaluation_results: Optional[List[Dict[str, Any]]] = None,
        extra_params: Optional[Dict[str, Any]] = None,
        artifacts: Optional[Dict[str, Any]] = None,
        provenance: str = "genuine",
        tags: Optional[Dict[str, str]] = None,
        run_name: Optional[str] = None,
    ) -> Optional[str]:
        """Logs dense, BM25, or hybrid retrieval experiment with verifiable evidence metrics."""
        dvc_info = self.get_dvc_stage_info()
        run_params = {
            "retriever_type": retriever_type,
            "top_k": top_k,
            "dense_weight": dense_weight,
            "sparse_weight": sparse_weight,
            "rrf_k": rrf_k,
            "similarity_threshold": similarity_threshold if similarity_threshold is not None else "none",
            "dvc_chunks_hash": dvc_info.get("chunks_hash", "unknown"),
        }
        if extra_params:
            run_params.update(extra_params)

        run_metrics = metrics or {}
        run_tags = {
            "component": "retrieval",
            "retriever_type": retriever_type,
            "provenance": provenance,
            "run_purpose": f"{retriever_type}_evaluation",
        }
        if tags:
            run_tags.update(tags)

        run_artifacts = artifacts or {}
        if evaluation_results:
            sanitized = [PrivacySanitizer.sanitize_dict(q) for q in evaluation_results]
            run_artifacts["evaluation_results"] = sanitized
        if "metrics_summary" not in run_artifacts:
            run_artifacts["metrics_summary"] = run_metrics

        name = run_name or f"retrieval_{retriever_type}_top{top_k}"
        return self._safe_log(
            experiment_name=EXP_RETRIEVAL,
            run_name=name,
            params=run_params,
            metrics=run_metrics,
            tags=run_tags,
            artifacts=run_artifacts,
        )

    # ==========================================
    # 4. LLM Generation Experiments
    # ==========================================

    def log_generation_experiment(
        self,
        provider: str,
        model_name: str,
        quantization: str,
        context_length: int = 4096,
        temperature: float = 0.2,
        max_tokens: int = 512,
        threads: int = 4,
        prompt_template: Optional[str] = None,
        metrics: Optional[Dict[str, float]] = None,
        evaluation_results: Optional[List[Dict[str, Any]]] = None,
        extra_params: Optional[Dict[str, Any]] = None,
        artifacts: Optional[Dict[str, Any]] = None,
        provenance: str = "genuine",
        tags: Optional[Dict[str, str]] = None,
        run_name: Optional[str] = None,
    ) -> Optional[str]:
        """Logs local GGUF generation experiment with claim-level evidence verification."""
        prompt_hash = PrivacySanitizer.hash_text(prompt_template) if prompt_template else "default"

        model_file = self.root_dir / "models" / model_name
        model_sha256 = "none"
        if model_file.exists():
            try:
                # Fast sample checksum for large model file
                h = hashlib.sha256()
                with open(model_file, "rb") as f:
                    chunk = f.read(1024 * 1024)  # First 1MB
                    h.update(chunk)
                model_sha256 = h.hexdigest()[:16]
            except Exception:
                pass

        run_params = {
            "provider": provider,
            "model_name": model_name,
            "quantization": quantization,
            "model_checksum": model_sha256,
            "context_length": context_length,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "threads": threads,
            "prompt_template_hash": prompt_hash,
        }
        if extra_params:
            run_params.update(extra_params)

        run_metrics = metrics or {}
        run_tags = {
            "component": "generation",
            "llm_provider": provider,
            "quantization": quantization,
            "provenance": provenance,
            "run_purpose": "generation_grounding_eval",
        }
        if tags:
            run_tags.update(tags)

        run_artifacts = artifacts or {}
        if evaluation_results:
            sanitized = [PrivacySanitizer.sanitize_dict(r) for r in evaluation_results]
            run_artifacts["evaluation_results"] = sanitized
        if "metrics_summary" not in run_artifacts:
            run_artifacts["metrics_summary"] = run_metrics

        name = run_name or f"gen_{model_name.split('.')[0]}_{quantization}"
        return self._safe_log(
            experiment_name=EXP_GENERATION,
            run_name=name,
            params=run_params,
            metrics=run_metrics,
            tags=run_tags,
            artifacts=run_artifacts,
        )


_GLOBAL_TRACKER: Optional[MLflowTracker] = None


def get_tracker() -> MLflowTracker:
    """Returns singleton instance of MLflowTracker."""
    global _GLOBAL_TRACKER
    if _GLOBAL_TRACKER is None:
        _GLOBAL_TRACKER = MLflowTracker()
    return _GLOBAL_TRACKER
