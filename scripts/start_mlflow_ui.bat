@echo off
set "MLFLOW_ALLOW_FILE_STORE=true"
set "MLFLOW_DISABLE_AGENT_HINT=1"
set "PROJECT_DIR=%~dp0.."
set "MLRUNS_DIR=%PROJECT_DIR%\mlruns"
set "VENV_DIR=%PROJECT_DIR%\.venv"

"%VENV_DIR%\Scripts\mlflow.exe" ui --backend-store-uri "%MLRUNS_DIR%" --host 127.0.0.1 --port 5000
