# RVCE Campus Information Assistant — Deployment Handoff Package
## Institution: RV College of Engineering, Bengaluru

This package contains all verified datasets, vector database files, relationship graphs, configuration templates, and automated restoration scripts required to reproduce the **AI-Powered Campus Information Assistant** on a new machine.

---

## 1. Package Directory Hierarchy

```text
deployment_handoff/
│
├── README_DEPLOYMENT.md            # Quickstart and package documentation
│
├── dvc/                            # DVC pipeline specifications and tracked assets
│   ├── DVC_REMOTE_SETUP.md         # DVC architecture and remote configuration
│   ├── dvc.yaml                    # DVC pipeline stages (normalize, chunk, evaluate)
│   ├── dvc.lock                    # Cryptographic content hashes and stage records
│   ├── artifact_inventory.json     # Pipeline artifact manifest
│   └── tracked_data/               # Materialized pipeline metrics & trackers
│
├── qdrant/                         # Vector database export and configuration
│   ├── collection_config.json      # Collection parameters (Cosine, 384 dims, indexes)
│   ├── QDRANT_RESTORE.md           # Qdrant restoration runbook
│   ├── metadata/                   # Sample record verification data
│   └── snapshots/embedded_data/    # Verified embedded Qdrant storage (10,009 points)
│
├── knowledge_base/                 # Core knowledge assets and relationship graphs
│   ├── knowledge_chunks/           # 10,009 knowledge chunks & canonical knowledge
│   ├── relationship_graph/         # Document relationships & context manifest
│   └── source_metadata/            # Embedding cache (SQLite) & source registries
│
├── model/                          # Local LLM model specification
│   ├── MODEL_SETUP.md              # Model specification & verification instructions
│   ├── model_manifest.json         # Pinned parameters, SHA-256 hash, and commit
│   └── download_instructions.txt   # Step-by-step cURL and CLI download commands
│
├── config/                         # Infrastructure and application configs
│   ├── docker-compose.yml          # Containerized deployment manifest
│   ├── .env.example                # Sanitized environment configuration template
│   ├── requirements.txt            # Python dependencies
│   └── application_config/         # Prometheus, Grafana, and embedding YAMLs
│
├── scripts/                        # Automated target-machine restoration scripts
│   ├── restore_dvc_assets.py       # Restores chunks, graphs, and canonical data
│   ├── restore_qdrant.py           # Restores Qdrant collection (10,009 points)
│   ├── verify_deployment_assets.py # Verifies integrity of all assets
│   └── generate_checksums.py       # Checksum generator and validator
│
├── documentation/                  # Deep-dive operational guides
│   ├── LOCAL_ASSET_INVENTORY.md    # Local-only asset audit table
│   ├── DEPLOYMENT_CHECKLIST.md     # Target machine deployment checklist
│   └── TROUBLESHOOTING.md          # Diagnostic and remediation runbook
│
└── checksums/
    └── SHA256SUMS.txt              # Cryptographic SHA-256 hashes of all packaged files
```

---

## 2. Fast-Track Deployment (3 Simple Commands)

### 1. Restore Data and Vector Database:
```bash
python deployment_handoff/scripts/restore_dvc_assets.py
python deployment_handoff/scripts/restore_qdrant.py
```

### 2. Download Model Binary:
```bash
mkdir -p models
curl -L -o models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
```

### 3. Verify and Launch Stack:
```bash
python deployment_handoff/scripts/verify_deployment_assets.py
docker compose up -d
```

---

## 3. Key Specifications

- **Total Knowledge Base Points in Qdrant:** **10,009 points** (100% indexed and preserved)
- **Embedding Model:** `BAAI/bge-small-en-v1.5` (FastEmbed ONNX, 384 dimensions)
- **Local LLM Model:** `Qwen2.5-1.5B-Instruct-GGUF` (Q4_K_M quantization)
- **Model Checksum:** `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`
- **Application Endpoints:**
  - Web Assistant UI: `http://localhost:8000`
  - Streamlit UI: `http://localhost:8501`
  - Grafana MLOps Dashboard: `http://localhost:3000` (`admin` / `admin`)
  - Prometheus Telemetry: `http://localhost:9090`
  - MLflow Tracking: `http://localhost:5000`
