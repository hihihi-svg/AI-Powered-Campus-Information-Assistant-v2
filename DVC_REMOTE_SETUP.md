# DVC Remote Setup & Data Versioning Architecture
## RVCE Campus Information Assistant

This document details the Data Version Control (DVC) architecture, remote configuration policy, and artifact restoration procedures for the AI-Powered Campus Information Assistant.

---

## 1. DVC Configuration Audit

The project uses DVC to version pipeline stages and large binary assets:

- **DVC Schema Version:** `2.0` (`dvc.yaml`, `dvc.lock`)
- **Active DVC Tracking Files:**
  - `data/embeddings/cache/embedding_cache.db.dvc` (FastEmbed SQLite cache, 17.5 MB)
- **DVC Stages:**
  1. `normalize`: Raw extracted records (`lmpp_companies.jsonl`, `pdf_pages.jsonl`, `placement_offers.jsonl`, `rvce_website/pages.jsonl`) -> `data/canonical/campus_knowledge.jsonl` (51.7 MB)
  2. `chunk`: `data/canonical/campus_knowledge.jsonl` -> `data/chunks/campus_chunks.jsonl` (70.9 MB, 21,196 chunks), `document_relationships.json` (2.6 MB), `context_statistics.json` (285 B)
  3. `evaluate_retrieval`: Hybrid retrieval evaluation over chunk corpus -> `data/reports/dvc_metrics.json`
- **Current Remote State:**
  - Inspection of `.dvc/config` confirms `analytics = false` with **no external cloud remote** (e.g. AWS S3, Google Drive, Azure Blob, or remote SSH) pre-configured.
  - All artifacts in the original environment were persisted in the local DVC cache (`.dvc/cache/files/md5/`).

---

## 2. Materialized Asset Inclusion (Zero Cloud Dependency)

Because no external cloud remote is attached to this repository, **all required data artifacts have been directly materialized and packaged inside this deployment handoff archive**.

Your teammate **does not need access to cloud storage or private DVC credentials** to run the complete RAG application.

### Packaged Assets:
| Artifact | File in Archive | MD5 Hash (`dvc.lock`) | Size | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Knowledge Chunks** | `knowledge_base/knowledge_chunks/campus_chunks.jsonl` | `cd39bf34587691fafa223896bf5ea4d8` | 70.9 MB | Full BM25 & exact retrieval corpus |
| **Canonical Knowledge** | `knowledge_base/knowledge_chunks/campus_knowledge.jsonl` | `e70ae65bb10b7e80088f96234f9e045c` | 51.7 MB | Normalized institutional records |
| **Relationship Graph** | `knowledge_base/relationship_graph/document_relationships.json` | `dd6283e747dbf515f43b7741632e50df` | 2.6 MB | Email thread & document graph |
| **Context Statistics** | `dvc/tracked_data/context_statistics.json` | `5ec312c1c4d31da749fac251b639e417` | 285 B | Token & chunk distribution metrics |
| **Embedding Cache** | `knowledge_base/source_metadata/embedding_cache.db` | `325e11fb7654b2d8595cd3dc12f32671` | 17.5 MB | 8,208 cached FastEmbed vectors |
| **Evaluation Metrics** | `dvc/tracked_data/dvc_metrics.json` | `dce60e9cb5c064ac988b1a0902096004` | 1.6 KB | DVC pipeline evaluation metrics |

---

## 3. Restoration Procedure

To restore all DVC and knowledge base assets into the target project data directory:

```bash
# Run the automated restoration script from the project root
python deployment_handoff/scripts/restore_dvc_assets.py
```

This places all files into their standard relative locations (`data/chunks/`, `data/canonical/`, `data/context/`, `data/embeddings/cache/`).

---

## 4. Configuring a New DVC Remote (Optional)

If your team wishes to establish an external shared DVC remote (e.g. AWS S3, Google Cloud Storage, or shared NAS), run the following commands on the target machine:

```bash
# Add a shared remote (example: AWS S3)
dvc remote add -d myremote s3://my-rvce-dvc-bucket/storage

# Configure credentials securely (never commit secrets to git!)
# Use environment variables or AWS CLI profile
export AWS_ACCESS_KEY_ID="your_access_key"
export AWS_SECRET_ACCESS_KEY="your_secret_key"

# Push the materialized data to the new remote
dvc push
```

---

## 5. Security & Privacy Safeguards

- **Zero Hardcoded Secrets:** No cloud access keys, bearer tokens, or storage passwords exist in `.dvc/config` or any packaged file.
- **Local Isolation:** All tracking uses relative paths and MD5 content hashes without leaking absolute Windows host directory paths.
