# Local Asset Inventory & Dependency Audit
## RVCE Campus Information Assistant

This inventory identifies all local-only, untracked, and system-dependent assets in the original development environment, documenting their inclusion status and restoration methods for target machines.

---

## 1. Asset Audit & Packaging Status

| Asset / File | Original Location | Required? | Included in ZIP? | Restoration Method |
| :--- | :--- | :--- | :--- | :--- |
| **Qdrant Vector Database** | `data/vector_store/qdrant/collection/rvce_campus_knowledge/storage.sqlite` | **Yes (Critical)** | **Yes (Packaged)** | Extracted via `scripts/restore_qdrant.py` into `data/vector_store/qdrant/`. Restores all 10,009 points. |
| **Qdrant Collection Metadata** | `data/vector_store/qdrant/meta.json` | **Yes (Critical)** | **Yes (Packaged)** | Extracted into `data/vector_store/qdrant/meta.json`. Contains collection and vector configs. |
| **Knowledge Chunks Corpus** | `data/chunks/campus_chunks.jsonl` | **Yes (Critical)** | **Yes (Packaged)** | Extracted via `scripts/restore_dvc_assets.py` into `data/chunks/campus_chunks.jsonl`. 70.9 MB. |
| **Canonical Dataset** | `data/canonical/campus_knowledge.jsonl` | **Yes (Pipeline)** | **Yes (Packaged)** | Extracted into `data/canonical/campus_knowledge.jsonl`. 51.7 MB. |
| **Document Relationship Graph** | `data/context/document_relationships.json` | **Yes (Hybrid RAG)** | **Yes (Packaged)** | Extracted into `data/context/document_relationships.json`. 2.6 MB. |
| **Context Statistics** | `data/context/context_statistics.json` | Yes | **Yes (Packaged)** | Extracted into `data/context/context_statistics.json`. |
| **Context Manifest** | `data/context/context_manifest.json` | Yes | **Yes (Packaged)** | Extracted into `data/context/context_manifest.json`. |
| **FastEmbed SQLite Cache** | `data/embeddings/cache/embedding_cache.db` | **Yes (Perf)** | **Yes (Packaged)** | Extracted into `data/embeddings/cache/embedding_cache.db`. 17.5 MB (8,208 cached vectors). |
| **Embedding Cache DVC Tracker** | `data/embeddings/cache/embedding_cache.db.dvc` | Yes | **Yes (Packaged)** | Extracted into `data/embeddings/cache/embedding_cache.db.dvc`. |
| **DVC Pipeline Definitions** | `dvc.yaml`, `dvc.lock` | Yes | **Yes (Packaged)** | Included in `dvc/`. |
| **DVC Evaluation Metrics** | `data/reports/dvc_metrics.json` | Yes | **Yes (Packaged)** | Extracted into `data/reports/dvc_metrics.json`. |
| **Source Registry & Stats** | `data/extracted/source_registry.json`, `indexing_report.json` | Yes | **Yes (Packaged)** | Extracted into `data/extracted/` and `data/reports/`. |
| **Extracted Raw Datasets** | `data/extracted/lmpp_companies.jsonl`, `placement_offers.jsonl`, `pdf_pages.jsonl`, `rvce_website/pages.jsonl` | Yes | **Yes (Packaged)** | Packaged in `knowledge_base/source_metadata/`. |
| **Qwen 2.5 1.5B GGUF Model** | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | **Yes (Critical)** | **Excluded (Size: 1.04 GB)** | Download via official Hugging Face URL. See `model/MODEL_SETUP.md`. Verified SHA-256 provided. |
| **Docker Compose Config** | `docker-compose.yml` | **Yes (Infra)** | **Yes (Packaged)** | Copied to root and `config/docker-compose.yml`. |
| **Environment Template** | `.env.example` | **Yes (Config)** | **Yes (Packaged)** | Sanitized template. Copy to `.env` on target machine. |
| **Prometheus Scrape Config** | `monitoring/prometheus/prometheus.yml`, `alerts.yml` | Yes (Monitoring) | **Yes (Packaged)** | Pre-configured under `config/application_config/`. |
| **Grafana Provisioning & Dashboards** | `monitoring/grafana/provisioning/...`, `dashboards/...` | Yes (Monitoring) | **Yes (Packaged)** | Pre-configured under `config/application_config/`. |
| **Raw Student Email Dumps** | `data/raw/email/` | Restricted (PII) | **Excluded (Privacy Policy)** | Private Gmail inbox dumps excluded to prevent student PII exposure. Full knowledge chunks are already extracted and included. |
| **Raw Email Attachments** | `data/extracted/email_attachments/` | Restricted (PII) | **Excluded (Privacy Policy)** | Contains student attachments. Chunks already indexed in Qdrant and `campus_chunks.jsonl`. |
| **Live Environment Variables** | `.env` | Secret | **Excluded (Security)** | Contains personal API tokens. Never shared. Safe template provided. |
| **Git Tracking History** | `.git/` | No | **Excluded** | Deployment handoff focuses strictly on reproducible runtime assets. |

---

## 2. Privacy & Institutional Security Audit

The RVCE Campus Information Assistant knowledge base originates partially from institutional email announcements, academic circulars, and placement notifications:

1. **Academic Circulars, Fees, Regulations & Placements:**
   - 100% preserved and included in `campus_chunks.jsonl` and `rvce_campus_knowledge` Qdrant vector database.
   - All 10,009 knowledge points are available for retrieval.
2. **Sensitive Personal Information Exclusion:**
   - Raw mailbox mbox/eml dumps (`data/raw/email/`) and raw personal attachments are excluded from the ZIP to comply with privacy guidelines.
   - All legitimate academic knowledge derived from them has been normalized into canonical knowledge chunks.
3. **Zero Secrets Policy:**
   - No `.env` secrets, LangSmith API keys, OpenAI API keys, or private SSH keys are included in any archive file.
