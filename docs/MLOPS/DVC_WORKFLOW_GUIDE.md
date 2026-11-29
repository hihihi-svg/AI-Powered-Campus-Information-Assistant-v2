# DVC Developer Workflow Guide

**Project:** RVCE Campus Information Assistant  
**Target Audience:** Machine Learning Engineers, Data Engineers, Maintainers  

---

## 1. Quick Reference Commands

| Goal | Command | Description |
|---|---|---|
| **Check DVC Status** | `dvc status` | Shows which tracked data files or pipeline stages have changed. |
| **Inspect Pipeline DAG** | `dvc dag` | Prints the directed acyclic graph of pipeline dependencies. |
| **Reproduce Pipeline** | `dvc repro` | Executes out-of-date stages up to the target output. |
| **Show Pipeline Metrics** | `dvc metrics show` | Displays key quantitative metrics (record counts, chunk counts, retrieval precision). |
| **Track a New File** | `dvc add <path>` | Creates a `.dvc` tracking file and updates `.gitignore`. |
| **Pull Data (if remote set)**| `dvc pull` | Fetches data files from the configured remote storage. |
| **Push Data (if remote set)**| `dvc push` | Pushes tracked data files to private storage. |

---

## 2. Standard Workflows

### 2.1 Adding or Ingesting New Data
When a new academic circular or placement file arrives:
1. Place raw file into `data/raw/pdfs/` or run the appropriate ingestion script in `src/ingestion/`.
2. Run `dvc repro normalize` to recompute the canonical dataset.
3. Check the diff with `git status` and `dvc status`.
4. Commit the updated `.dvc` or `dvc.lock` file to Git:
   ```bash
   git add dvc.lock data/reports/
   git commit -m "data: update canonical knowledge base with Nov 2026 circulars"
   ```

### 2.2 Updating Preprocessing Parameters
Parameters are centralized in `params.yaml`. For instance, to test a larger chunk size:
1. Edit `params.yaml`:
   ```yaml
   chunking:
     target_chunk_size: 1000
     chunk_overlap: 150
   ```
2. Run `dvc repro chunk`. DVC automatically identifies that `normalize` is clean and starts execution from `chunk`.
3. Evaluate retrieval performance:
   ```bash
   dvc repro evaluate_retrieval
   dvc metrics show
   ```

### 2.3 Restoring an Earlier Dataset Version
Because Git tracks `dvc.lock` and `.dvc` files:
1. Check out the previous Git commit:
   ```bash
   git checkout <commit-hash> -- data/canonical/campus_knowledge.jsonl.dvc
   ```
2. Restore the matching data file from the local DVC cache:
   ```bash
   dvc checkout data/canonical/campus_knowledge.jsonl.dvc
   ```

### 2.4 Rebuilding the Qdrant Vector Database
If `data/vector_store/qdrant` is deleted or needs refreshing:
```bash
python scripts/precompute_embeddings.py
```
This loads all chunks from `data/chunks/campus_chunks.jsonl` and uses the SQLite cache in `data/embeddings/cache/embedding_cache.db` to reconstruct the collection in seconds without calling embedding inference.

---

## 3. Configuring a Storage Remote (Future Setup)

To set up an external private storage remote (e.g., local network drive or private AWS S3 bucket):

```bash
# Example: Local team NAS / shared folder
dvc remote add -d local_backup Z:/mlops/dvc_storage

# Example: Private AWS S3 bucket (with IAM credentials)
# dvc remote add -d s3_storage s3://my-private-rvce-data-bucket/dvc
# dvc config core.autostage true
```

> **Warning:** Never configure a public or unauthenticated cloud remote. Raw Gmail data and student circulars must remain private.
