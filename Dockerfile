# =============================================================================
# Production Dockerfile for RVCE Campus Information Assistant
# Supports: FastAPI RAG Backend, Hybrid Qdrant + BM25, CPU Qwen2.5 GGUF, MLflow
# =============================================================================

FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CMAKE_ARGS="-DGGML_BLAS=OFF" \
    PORT=8000 \
    HOST=0.0.0.0 \
    OMP_NUM_THREADS=4 \
    OPENBLAS_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    OMP_WAIT_POLICY=PASSIVE \
    LLM_THREADS=4 \
    FASTEMBED_THREADS=2

# Install native compilation toolchain and diagnostic tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    libopenblas-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency specifications first to leverage Docker layer caching
COPY requirements.txt .

# Upgrade pip and install all Python requirements
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements.txt

# Pre-cache FastEmbed BAAI/bge-small-en-v1.5 model weights to prevent cold-start downloads
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='BAAI/bge-small-en-v1.5')"

# Create directory scaffolding for volume mounts
RUN mkdir -p /app/data /app/models /app/mlruns /app/logs /app/config /app/static /app/src

# Copy application source code, configurations, and static web UI
COPY config/ /app/config/
COPY src/ /app/src/
COPY static/ /app/static/

EXPOSE 8000 5000

# Health check targeting FastAPI /health endpoint
HEALTHCHECK --interval=20s --timeout=10s --start-period=45s --retries=3 \
    CMD curl -f http://127.0.0.1:8000/health || exit 1

# Launch single-worker Uvicorn (single worker required for embedded Qdrant disk locking)
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
