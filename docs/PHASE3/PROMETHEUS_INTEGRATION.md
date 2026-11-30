# Phase 3 MLOps — Prometheus Integration
## RVCE Campus Information Assistant

This document details the Prometheus monitoring configuration, metric exposition endpoints, instrumentation architecture, and alerting rules implemented for the AI-Powered Campus Information Assistant.

---

## 1. Monitoring Stack Overview

The monitoring infrastructure operates as a real-time observability telemetry system deployed alongside the FastAPI backend, Qdrant vector database, and MLflow tracking server via Docker Compose.

| Component | Container Name | Port | Role |
| :--- | :--- | :--- | :--- |
| **FastAPI Backend** | `rvce-backend` | `8000` | Exposes application & RAG pipeline metrics at `/metrics` |
| **Prometheus Server** | `rvce-prometheus` | `9090` | Timeseries database, scrapes targets every 15s, evaluates alerts |
| **Grafana** | `rvce-grafana` | `3000` | Real-time monitoring dashboards & visualization |
| **Node Exporter** | `rvce-node-exporter` | `9100` | Host VM OS/hardware metrics (CPU, RAM, disk, network) |
| **cAdvisor** | `rvce-cadvisor` | `8080` | Container-level resource metrics (cgroup CPU, memory, throttling) |

---

## 2. Metric Endpoints & Scrape Configurations

Prometheus collects metrics using a pull-based model configured in `monitoring/prometheus/prometheus.yml`:

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s
  scrape_timeout: 10s

rule_files:
  - "alerts.yml"

scrape_configs:
  - job_name: "rvce-backend"
    metrics_path: "/metrics"
    static_configs:
      - targets: ["rvce-backend:8000"]
        labels:
          service: "rvce-campus-assistant"
          env: "production"

  - job_name: "node-exporter"
    static_configs:
      - targets: ["node-exporter:9100"]
        labels:
          role: "host-metrics"

  - job_name: "cadvisor"
    static_configs:
      - targets: ["cadvisor:8080"]
        labels:
          role: "container-metrics"
```

---

## 3. Metric Taxonomy & Dictionary

The system registers Prometheus metrics via `prometheus_client` in `src/monitoring/metrics.py`.

### A. HTTP & API Metrics

| Metric Name | Type | Labels | Description |
| :--- | :--- | :--- | :--- |
| `http_requests_total` | Counter | `method`, `endpoint`, `status` | Total HTTP requests handled by FastAPI middleware |
| `http_request_duration_seconds` | Histogram | `method`, `endpoint` | Latency distribution of HTTP requests (buckets: 10ms to 60s) |
| `backend_start_time_seconds` | Gauge | None | Unix epoch timestamp of application startup |

### B. RAG Pipeline Metrics

| Metric Name | Type | Labels | Description |
| :--- | :--- | :--- | :--- |
| `rag_queries_total` | Counter | `status` (`success`, `error`, `empty_retrieval`) | Cumulative count of queries executed through RAG pipeline |
| `rag_query_duration_seconds` | Histogram | `status` | End-to-end RAG pipeline latency (retrieval + generation) |
| `rag_retrieval_duration_seconds` | Histogram | `stage` (`dense`, `bm25`, `exact_entity`, `rrf`, `context_assembly`) | Granular execution latency per retrieval sub-component |
| `rag_retrieved_chunks_total` | Counter | None | Total number of knowledge base chunks retrieved |
| `rag_chunks_per_query` | Histogram | None | Distribution of chunks assembled into context per query |

### C. LLM Generation Metrics

| Metric Name | Type | Labels | Description |
| :--- | :--- | :--- | :--- |
| `llm_generation_duration_seconds` | Histogram | `provider`, `model` | Inference execution latency of local GGUF model |
| `llm_response_tokens_total` | Counter | `provider`, `model` | Approximate or recorded token count produced by LLM |
| `llm_response_characters` | Histogram | `provider` | Character length distribution of generated answers |

---

## 4. Privacy & Cardinality Controls

In compliance with institutional security and privacy policies (RVCE student records, faculty emails, USNs):
1. **Zero Raw User Query Labels:** Raw text or normalized queries are **never** used as Prometheus metric labels.
2. **Zero PII Exposure:** No student names, USNs, faculty contact emails, or phone numbers enter metric dimensions.
3. **Bounded Endpoint Cardinality:** HTTP path normalization collapses parameterized or unrecognized routes into fixed classes: `/`, `/query`, `/health`, `/metrics`, `/docs`, `/static`, and `other`.
4. **Controlled Status Codes:** Status codes are recorded as exact standard numeric strings (`200`, `422`, `429`, `500`) avoiding dynamic string explosions.

---

## 5. Prometheus Alerting Rules

Alerting rules are defined in `monitoring/prometheus/alerts.yml` and evaluated every 15 seconds:

1. **`BackendServiceUnavailable` (Severity: Critical)**
   - Expr: `up{job="rvce-backend"} == 0`
   - Duration: `1m`
   - Description: FastAPI application instance is down or unreachable.

2. **`HighHttpServerErrorRate` (Severity: Critical)**
   - Expr: `sum(rate(http_requests_total{status=~"5.."}[2m])) / sum(rate(http_requests_total[2m])) > 0.05`
   - Duration: `2m`
   - Description: HTTP 5xx error rate exceeds 5% of total traffic.

3. **`HighP95Latency` (Severity: Warning)**
   - Expr: `histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{endpoint="/query"}[5m])) by (le)) > 45`
   - Duration: `3m`
   - Description: 95th percentile RAG query latency on CPU exceeds 45 seconds.

4. **`HighBackendMemoryUsage` (Severity: Warning)**
   - Expr: `container_memory_usage_bytes{name="rvce-backend"} > 6000000000`
   - Duration: `2m`
   - Description: Backend container memory exceeds 6 GB (approaching host budget).

5. **`RAGGenerationFailuresDetected` (Severity: Warning)**
   - Expr: `rate(rag_queries_total{status="error"}[5m]) > 0`
   - Duration: `1m`
   - Description: Local LLM generation failure or exception encountered.

---

## 6. Verification Commands

To check Prometheus scrape target status from CLI:
```bash
curl -s http://localhost:9090/api/v1/targets | jq .data.activeTargets
```

To test backend metric exposition:
```bash
curl -s http://localhost:8000/metrics | grep rag_
```
