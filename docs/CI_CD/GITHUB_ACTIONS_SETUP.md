# GitHub Actions Setup Guide

## 1. Repository Prerequisites

1. Commit and push the `.github/workflows/`, `pytest.ini`, `requirements-ci.txt`, `requirements-ml-ci.txt`, new CI/ML tests, and `docs/CI_CD/` files to the `main` branch of:
   `https://github.com/hihihi-svg/AI-Powered-Campus-Information-Assistant-v2`
2. In GitHub → **Settings → Actions → General**, confirm:
   - **Actions permissions:** Allow all actions and reusable workflows (or allow verified creators + `hadolint/hadolint-action`).
   - **Workflow permissions:** Read repository contents and packages permissions (least privilege).

## 2. Running Workflows Manually (`workflow_dispatch`)

Every workflow supports manual triggering from **GitHub → Actions**:

- **CI (`ci.yml`):** Select **CI** → **Run workflow** → `main`.
- **ML Validation (`ml-validation.yml`):** Select **ML Validation** → **Run workflow** → toggle `verify_deepeval` (default `true`).
- **Docker Validation (`docker-validation.yml`):** Select **Docker Validation** → **Run workflow** → toggle `build_full_image` (`true` for full Buildx image verification, `false` for fast config/Hadolint/`promtool` check).
- **Deploy to Azure VM (`deploy-azure.yml`):** Select **Deploy to Azure VM** → **Run workflow** → leave `dry_run: true` for the first validation run!

## 3. Configuring GitHub Environment & Secrets for Azure Deployment

Deployment remains **disabled** until you complete all 4 steps below:

1. Open **GitHub → Settings → Environments → New environment** and create:
   `production-azure`
2. Under **Deployment protection rules** for `production-azure`:
   - Enable **Required reviewers** and add yourself.
   - Restrict **Deployment branches and tags** to `Selected branches` → `main`.
3. Under **Environment secrets** (`production-azure`), add these exact 4 secrets:

| Secret Name | Value to Set | Notes |
|---|---|---|
| `AZURE_HOST` | `20.187.112.236` | Public IP of `campus-assistant-vm` |
| `AZURE_USERNAME` | `azureuser` | Existing Ubuntu VM user |
| `AZURE_SSH_PRIVATE_KEY` | Full contents of `$env:USERPROFILE\.ssh\campus-assistant-vm_key.pem` | Copy raw PEM text including `BEGIN`/`END` headers; never commit to Git |
| `AZURE_DEPLOY_PATH` | `/home/azureuser/AI-Powered-Campus-Information-Assistant-v2` | Existing project directory on Azure VM |

4. Under **GitHub → Settings → Secrets and variables → Actions → Variables** (Repository variables):
   - Add `ENABLE_AZURE_DEPLOY` = `true` **only when ready to activate deployment** (set to `false` or delete to disable instantly).

## 4. Optional Remote DVC Credentials

`.dvc/config` contains zero credentials (`analytics = false`). If you later configure a cloud DVC remote (e.g., Azure Blob / S3 / Google Drive), store remote credentials strictly in GitHub Secrets and execute `dvc pull` only inside a dedicated, manually triggered workflow—never in default `ci.yml`.
