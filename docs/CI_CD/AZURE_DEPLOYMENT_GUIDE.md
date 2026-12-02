# Azure Continuous Deployment Guide

## 1. Target Infrastructure (Preserved)

- **VM:** `campus-assistant-vm` (`Ubuntu 22.04`, `20.187.112.236`, user `azureuser`)
- **Project Directory:** `/home/azureuser/AI-Powered-Campus-Information-Assistant-v2`
- **Compose Stack:** `docker-compose.yml` + VM-side `docker-compose.azure.yml` (adds `rvce-streamlit` bound to `127.0.0.1:8501` and memory/CPU caps for the 2-vCPU VM)
- **Public Access:** Cloudflare Tunnel (`cloudflared-quick.service`) → `127.0.0.1:8501` (Streamlit only)
- **Private Admin Services:** FastAPI (`8000`), MLflow (`5000`), Grafana (`3000`), Prometheus (`9090`), cAdvisor (`8080`), Node Exporter (`9100`) — accessible only via SSH port forwarding.

## 2. What `deploy-azure.yml` Does Step by Step

1. **Gate Check:** Runs only if `vars.ENABLE_AZURE_DEPLOY == 'true'`, `CI` passed on `main` (or manual dispatch), and a reviewer approves the `production-azure` environment.
2. **Pre-Flight Data Guard:** Verifies `.env`, `data/vector_store/qdrant`, `mlruns`, and `models` exist on the VM before touching Git or Docker.
3. **Dry-Run Support:** When triggered manually with `dry_run: true`, fetches `origin/main`, validates Docker Compose config, prints container status, and exits with zero changes.
4. **Fast-Forward Code Update:** Runs `git pull --ff-only origin main` (never overwrites `.env`, `docker-compose.azure.yml`, or untracked runtime data).
5. **Conditional Image Build:** Rebuilds `backend` **only** when `Dockerfile` or `requirements.txt` changed (or `rebuild_images: true` was selected).
6. **Non-Destructive Rollout:** Executes `docker compose -f docker-compose.yml -f docker-compose.azure.yml up -d`. **Never** runs `down -v`, `volume prune`, or `system prune`.
7. **Post-Deploy Health Checks:** Verifies HTTP `200`/`302`/`307` on `127.0.0.1` for FastAPI, MLflow, Grafana, Prometheus, cAdvisor, Node Exporter, and Streamlit.

## 3. First-Time Safe Activation Checklist

1. Configure the 4 Secrets in GitHub Environment `production-azure` (`AZURE_HOST`, `AZURE_USERNAME`, `AZURE_SSH_PRIVATE_KEY`, `AZURE_DEPLOY_PATH`).
2. Confirm clean git status on Azure VM (`git status` shows no conflicting edits to tracked files).
3. Set repository variable `ENABLE_AZURE_DEPLOY = true`.
4. Trigger **Deploy to Azure VM** manually with **`dry_run = true`** first and confirm green output.
5. Only after the dry run passes cleanly, execute a real deployment (`dry_run = false`).

## 4. Rollback Procedure (If Ever Needed)

```bash
ssh -i "$env:USERPROFILE\.ssh\campus-assistant-vm_key.pem" azureuser@20.187.112.236
cd ~/AI-Powered-Campus-Information-Assistant-v2
git log --oneline -n 5
git checkout <PREVIOUS_GOOD_SHA>
docker compose -f docker-compose.yml -f docker-compose.azure.yml up -d
```
