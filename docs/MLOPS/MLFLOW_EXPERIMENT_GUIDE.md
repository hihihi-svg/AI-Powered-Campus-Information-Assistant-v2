# MLflow Experiment Operations Guide

## 1. Quick Start

### Starting the MLflow UI
Launch the interactive web UI using the preconfigured launcher:
```bash
scripts\start_mlflow_ui.bat
```
Or directly from shell:
```bash
set MLFLOW_ALLOW_FILE_STORE=true
.venv\Scripts\mlflow.exe ui --backend-store-uri ./mlruns --host 127.0.0.1 --port 5000
```
Open your browser at: **[http://127.0.0.1:5000](http://127.0.0.1:5000)**

---

## 2. Running Automated Benchmark Experiments

Execute the complete 4-track experiment runner:
```bash
cmd /c run_python.bat scripts/run_mlflow_experiments.py
```

This script automatically executes:
1. FastEmbed throughput and SQLite cache metrics.
2. Hybrid RRF retrieval benchmarks across `top_k=5` and `top_k=3`.
3. Local llama.cpp Qwen2.5 GGUF generation latency and grounding telemetry.
4. DVC + Git integrated end-to-end evaluation.

---

## 3. Integrating Tracking into Custom Code

### Basic Usage via Singleton Tracker
```python
from src.mlops.mlflow_tracker import get_tracker

tracker = get_tracker()

# Log an embedding experiment
run_id = tracker.log_embedding_experiment(
    model_name="BAAI/bge-small-en-v1.5",
    dimensions=384,
    batch_size=64,
    metrics={
        "throughput_docs_per_sec": 28.5,
        "avg_latency_ms_per_doc": 35.1,
        "cache_hit_rate": 0.94,
    },
    run_name="custom_bge_small_run",
)
```

### Context Manager Usage
```python
with tracker.track_run("RVCE_Retrieval_Experiments", run_name="custom_hybrid_run") as run:
    # Run retrieval
    chunks = retriever.retrieve(query="...", top_k=5)
    # Log metrics
    tracker._mlflow.log_metric("retrieval_latency_ms", 145.2)
    tracker._mlflow.log_param("k_value", 5)
```

---

## 4. Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `MLFLOW_TRACKING_URI` | `./mlruns` | Root directory for file-based experiment tracking store. |
| `MLFLOW_TRACKING_ENABLED` | `true` | Set to `false` to disable MLflow logging globally. |
| `MLFLOW_ALLOW_FILE_STORE` | `true` | Required for MLflow 3.x to allow local directory stores. |
| `MLFLOW_DISABLE_AGENT_HINT` | `1` | Suppresses prompt suggestions from CLI logs. |

---

## 5. MLflow UI Navigation Guide

1. **Experiments Sidebar**:
   - Select `RVCE_Embedding_Experiments` to view caching throughput.
   - Select `RVCE_Retrieval_Experiments` to evaluate MRR and hit rate.
   - Select `RVCE_RAG_Generation_Experiments` to inspect grounding ratios and tokens/sec.
   - Select `RVCE_End_to_End_RAG_Evaluation` to check full pipeline quality against Git commit SHAs.
2. **Comparing Runs**:
   - Check the boxes next to `hybrid_rrf_top5_direct` and `hybrid_rrf_top3_direct`.
   - Click **Compare** to view side-by-side metric charts (latency vs recall vs precision).
3. **Artifact Explorer**:
   - Click any run (e.g. `hybrid_rrf_top5_direct`) -> navigate to the **Artifacts** tab.
   - Inspect `retrieval_queries_breakdown.json` to review query hits with all PII safely redacted.
