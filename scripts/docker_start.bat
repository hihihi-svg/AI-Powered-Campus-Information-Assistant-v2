@echo off
echo Starting RVCE Campus Assistant Docker Stack...
docker compose up -d --build
echo.
echo Waiting for services to become healthy...
timeout /t 10 /nobreak >nul
docker compose ps
echo.
echo Backend URL: http://localhost:8000
echo MLflow URL:  http://localhost:5000
