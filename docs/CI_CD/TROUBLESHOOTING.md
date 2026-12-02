# CI/CD Troubleshooting Guide

## 1. `ci.yml` Failures

| Symptom | Cause | Fix |
|---|---|---|
| `MlflowException: The filesystem tracking backend is in maintenance mode` | MLflow 3.x requires explicit opt-in for local file stores in tests | Already set in `ci.yml` & `ml-validation.yml` (`MLFLOW_ALLOW_FILE_STORE=true`); set `$env:MLFLOW_ALLOW_FILE_STORE="true"` when running locally |
| `ModuleNotFoundError: No module named 'prometheus_client'` (local) | Local `.venv` missing monitoring packages | Run `pip install -r requirements-ci.txt` in `.venv` |
| `SECURITY FAILURE: Forbidden sensitive/binary files tracked in Git` | Someone accidentally ran `git add .env` or `*.pem` | Remove from Git index with `git rm --cached <file>` and verify `.gitignore` |
| `ruff check` fails on `E9`/`F82` | Syntax error or undefined variable in `src/`, `tests/`, or `monitoring/` | Fix the reported line and re-run `ruff check --select E9,F63,F7,F82 src tests monitoring streamlit_app.py` |

## 2. `ml-validation.yml` Failures

| Symptom | Cause | Fix |
|---|---|---|
| FastEmbed download slow or rate-limited | Cold runner cache for `BAAI/bge-small-en-v1.5` | Re-run job; `actions/cache@v4` caches `~/.cache/fastembed` across runs |
| DeepEval tries to call OpenAI API | `OPENAI_API_KEY` accidentally set or wrong judge provider | Tests in `tests/evaluation/test_deepeval_integration.py` use `CampusJudgeModel(provider="mock")` offline; never inject live API keys into `ml-validation.yml` |

## 3. `docker-validation.yml` Failures

| Symptom | Cause | Fix |
|---|---|---|
| `hadolint` fails on Dockerfile error | Invalid Dockerfile instruction or unpinned syntax error | Inspect line reported by Hadolint; warnings do not fail (`failure-threshold: error`) |
| `promtool check rules` fails | Syntax error in `monitoring/prometheus/alerts.yml` | Validate PromQL expression locally before pushing |
| `docker-image-build` skipped on PR | By design — full image build runs on push to `main` or manual dispatch with `build_full_image=true` to save runner minutes | Run **Docker Validation** manually with `build_full_image: true` |

## 4. `deploy-azure.yml` Failures

| Symptom | Cause | Fix |
|---|---|---|
| Workflow skipped after CI passes | `vars.ENABLE_AZURE_DEPLOY` is not `'true'` (safe default) | Follow `docs/CI_CD/GITHUB_ACTIONS_SETUP.md` to configure Environment `production-azure` & Secrets first |
| `git pull --ff-only origin main` fails on VM | Uncommitted tracked edits exist on Azure VM | SSH to VM, inspect `git status` / `git diff`, stash or commit cleanly before re-running |
| `Permission denied (publickey)` during SSH | `AZURE_SSH_PRIVATE_KEY` secret truncated or missing newline | Re-paste complete `.pem` contents into `production-azure` Environment secret |
| Health check fails (`HTTP 000` or `503`) | Container still initializing (`rvce-backend` loads Qwen GGUF + Qdrant) | Check `docker logs rvce-backend --tail 50` on Azure VM; increase sleep/retry if needed |
