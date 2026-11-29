"""Audit all experiments and runs in mlruns/ directory.
Produces a detailed inventory of run parameters, metrics, tags, artifacts, and assesses provenance.
Also applies provenance=unverified tag to all existing historical/synthetic runs.
"""

import os
import json
import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MLRUNS = ROOT / "mlruns"

os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

import mlflow
from mlflow.tracking import MlflowClient

client = MlflowClient(tracking_uri=str(MLRUNS))
experiments = client.search_experiments()

audit_records = []

print(f"Total experiments found: {len(experiments)}")
for exp in experiments:
    print(f"\nExperiment: {exp.name} (ID: {exp.experiment_id})")
    runs = client.search_runs(experiment_ids=[exp.experiment_id], max_results=100)
    print(f"  Total runs: {len(runs)}")
    for r in runs:
        run_id = r.info.run_id
        run_name = r.data.tags.get("mlflow.runName", "Unnamed")
        tags = r.data.tags
        params = r.data.params
        metrics = r.data.metrics
        status = r.info.status
        start_time = r.info.start_time
        end_time = r.info.end_time
        
        # Determine provenance
        # Runs logged in previous turn used synthetic sample or bounded mock telemetry
        existing_provenance = tags.get("provenance")
        if not existing_provenance:
            provenance = "unverified"
            # Tag the run as unverified in MLflow tracking store
            client.set_tag(run_id, "provenance", "unverified")
            client.set_tag(run_id, "audit_status", "flagged_arbitrary_or_synthetic")
        else:
            provenance = existing_provenance

        # Check artifacts
        artifacts = []
        try:
            art_list = client.list_artifacts(run_id)
            artifacts = [a.path for a in art_list]
        except Exception as e:
            artifacts = [f"error_listing: {e}"]

        record = {
            "experiment_id": exp.experiment_id,
            "experiment_name": exp.name,
            "run_id": run_id,
            "run_name": run_name,
            "status": status,
            "start_time": start_time,
            "end_time": end_time,
            "provenance": provenance,
            "params": params,
            "metrics": metrics,
            "tags": tags,
            "artifacts": artifacts,
        }
        audit_records.append(record)
        print(f"    - [{provenance}] {run_name} (ID: {run_id[:8]}) | Params: {len(params)} | Metrics: {len(metrics)} | Artifacts: {artifacts}")

# Save JSON audit report
audit_path = ROOT / "data" / "reports" / "mlflow_provenance_audit.json"
audit_path.parent.mkdir(parents=True, exist_ok=True)
with open(audit_path, "w", encoding="utf-8") as f:
    json.dump(audit_records, f, indent=2)

print(f"\nSaved provenance audit JSON to {audit_path}")
