# Phase 3 MLOps — Monitoring Architecture
## RVCE Campus Information Assistant

This document provides a comprehensive systems architecture reference for the monitoring subsystem, covering telemetry data flows, privacy engineering, Windows/WSL2 host monitoring dynamics, and the operational lifecycle.

---

## 1. System Topology & Telemetry Data Flow

The monitoring architecture employs a hybrid instrumentation and telemetry collection pipeline designed for local, low-overhead containerized deployment:

```mermaid
flowchart TD
    subgraph Client["Client Tier"]
        Browser["User Browser / Streamlit"]
    end

    subgraph App["FastAPI Backend (rvce-backend:8000)"]
        Middleware["Metrics Middleware<br/>(Request Latency & Count)"]
        RAG["RAG Pipeline<br/>(HybridRetriever & Generator)"]
        RAGTracer["RAGTracer Telemetry Collector"]
        MetricsRegistry["Prometheus Metrics Registry<br/>(prometheus_client)"]
        MetricsEndpoint["/metrics HTTP Endpoint"]

        Middleware --> MetricsRegistry
        RAG --> RAGTracer --> MetricsRegistry
        MetricsRegistry --> MetricsEndpoint
    end

    subgraph Exporters["Host & Container Exporters"]
        NodeExp["Node Exporter (:9100)<br/>WSL2 Linux VM Metrics"]
        cAdv["cAdvisor (:8080)<br/>Docker Container cgroups"]
    end

    subgraph Monitoring["Observability Tier"]
        Prom["Prometheus (:9090)<br/>Scrapes /metrics every 15s<br/>Evaluates alerts.yml"]
        Graf["Grafana (:3000)<br/>Auto-provisioned Dashboard<br/>uid: rvce-mlops-rag-monitor"]

        Prom -->|Scrape| MetricsEndpoint
        Prom -->|Scrape| NodeExp
        Prom -->|Scrape| cAdv
        Graf -->|PromQL Queries| Prom
    end

    Browser -->|POST /query| Middleware
```

### Telemetry Pipeline Lifecycle:
1. **Request Intake:** When a request hits `/query`, FastAPI middleware records the initial timestamp.
2. **Retrieval Tracking:** `RAGTracer` hooks measure stage latency across:
   - Dense retrieval (FastEmbed BAAI/bge-small-en-v1.5)
   - Sparse retrieval (BM25)
   - Exact entity matching
   - Reciprocal Rank Fusion (RRF)
   - Context assembly & deduplication
   Each timing is immediately pushed to `rag_retrieval_duration_seconds` histogram buckets.
3. **Inference Tracking:** LLM generation duration, token throughput, and response character lengths are recorded in `llm_generation_duration_seconds` and `llm_response_tokens_total`.
4. **Scraping:** Prometheus queries `http://rvce-backend:8000/metrics` every 15 seconds.
5. **Dashboard Rendering:** Grafana queries Prometheus via PromQL and updates panels every 10 seconds.

---

## 2. Privacy & Data Protection Safeguards

RVCE administrative data contains student USNs, academic transcripts, departmental notices, and email addresses. To comply with institutional privacy requirements:

1. **No User Query Strings in Metric Labels:**
   - Raw queries (`"What is the USN format?"`) are **never** attached to metric labels.
   - Using user inputs as label values causes high cardinality issues in timeseries databases and violates privacy guidelines.
2. **Redacted Internal Identifiers:**
   - Error traces and exception strings are categorized into fixed taxonomy codes (`timeout`, `model_error`, `validation_error`) rather than exposing raw stack traces in metrics.
3. **Controlled Cardinality:**
   - Endpoints are normalized (`/`, `/query`, `/health`, `/metrics`, `/docs`, `/static`, `other`).
   - Status codes are strictly integer strings (`200`, `422`, `429`, `500`).

---

## 3. Host System & WSL2 Monitoring Boundaries

Operating Docker Desktop on Windows 11 with the WSL2 backend introduces specific environmental considerations:

1. **Node Exporter Scope:**
   - `rvce-node-exporter` runs inside a Linux container within the WSL2 virtual machine (`docker-desktop`).
   - It monitors the **WSL2 Linux VM kernel and virtual memory/CPU allocation**, not the bare-metal Windows 11 host directly.
   - For example, total memory reported corresponds to the WSL2 memory limit (typically ~8 GB to 12 GB), which accurately reflects the resource boundary accessible to the backend.
2. **cAdvisor Scope:**
   - cAdvisor hooks directly into the Docker daemon socket (`/var/run/docker.sock`) and Linux cgroups (`/sys/fs/cgroup`).
   - It captures container-level metrics: `rvce-backend`, `rvce-prometheus`, `rvce-grafana`, `rvce-mlflow`, `node-exporter`, and `cadvisor`.
3. **Process-Level Redundancy:**
   - `src/monitoring/metrics.py` leverages `prometheus_client`'s built-in process collector to report `process_cpu_seconds_total` and `process_resident_memory_bytes` directly from the Python backend process, guaranteeing exact memory tracking independent of cgroup driver compatibility.

---

## 4. Runbook: Operational Procedures

### Starting the Stack
```bash
docker compose up -d
```

### Verifying Service Health
```bash
# Verify Prometheus scrape targets are all UP
curl -s http://localhost:9090/api/v1/targets | jq '.data.activeTargets[] | {job: .labels.job, health: .health}'

# Verify Grafana dashboard is loaded
curl -s -u admin:admin http://localhost:3000/api/dashboards/uid/rvce-mlops-rag-monitor | jq .dashboard.title
```

### Accessing Dashboards
- **Grafana Web UI:** `http://localhost:3000`
  - Default Username: `admin`
  - Default Password: `admin` (or configured via `.env`)
  - Direct Dashboard Link: `http://localhost:3000/d/rvce-mlops-rag-monitor`
- **Prometheus Web UI:** `http://localhost:9090`
- **Backend Metrics:** `http://localhost:8000/metrics`

### Stopping the Stack
```bash
docker compose down
```
*(Persistent data volumes `prometheus_data` and `grafana_data` retain metrics and dashboard state across restarts).*
