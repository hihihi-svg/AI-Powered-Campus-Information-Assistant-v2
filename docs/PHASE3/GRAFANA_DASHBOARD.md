# Phase 3 MLOps — Grafana Dashboard Design
## RVCE Campus Assistant — MLOps Monitoring

This document details the configuration, panel hierarchy, PromQL query architecture, and visual layout of the pre-provisioned Grafana Dashboard (`RVCE Campus Assistant — MLOps Monitoring`).

---

## 1. Dashboard Provisioning

Grafana is provisioned automatically on container startup without requiring manual UI configuration:
- **Datasource Provisioner:** `monitoring/grafana/provisioning/datasources/datasource.yml` connects Prometheus at `http://prometheus:9090`.
- **Dashboard Provisioner:** `monitoring/grafana/provisioning/dashboards/dashboards.yml` scans `/var/lib/grafana/dashboards`.
- **Dashboard Definition:** `monitoring/grafana/dashboards/rvce_mlops_monitoring.json`
- **Dashboard UID:** `rvce-mlops-rag-monitor`
- **Access URL:** `http://localhost:3000/d/rvce-mlops-rag-monitor` (Default credentials: `admin` / `admin`).

---

## 2. Dashboard Sections & Panel Inventory

The dashboard is structured into 5 logical monitoring rows containing 26 panels.

### Section A — Application & API Overview

| Panel Title | Visual Type | PromQL Query | Unit / Range |
| :--- | :--- | :--- | :--- |
| **API Status** | Stat | `up{job="rvce-backend"}` | `1` = Healthy (Green), `0` = Down (Red) |
| **Total HTTP Requests** | Stat | `sum(http_requests_total)` | Short count |
| **Active RAG Queries** | Stat | `sum(rag_queries_total{status="success"})` | Queries count |
| **Backend Uptime** | Stat | `time() - backend_start_time_seconds` | Elapsed duration (seconds/hours) |
| **HTTP Request Rate (by Endpoint)** | Time Series | `sum(rate(http_requests_total[1m])) by (endpoint)` | Requests / second (`reqps`) |
| **HTTP Status Code Distribution** | Time Series | `sum(rate(http_requests_total[1m])) by (status)` | Requests / second (`reqps`) |
| **API Latency Percentiles (p50, p90, p99)** | Time Series | `histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))` | Milliseconds / Seconds (`s`) |

---

### Section B — RAG Performance & Retrieval Latency

| Panel Title | Visual Type | PromQL Query | Unit / Range |
| :--- | :--- | :--- | :--- |
| **RAG Query Throughput** | Time Series | `sum(rate(rag_queries_total[1m])) by (status)` | Queries / second (`qps`) |
| **End-to-End RAG Latency Percentiles** | Time Series | `histogram_quantile(0.95, sum(rate(rag_query_duration_seconds_bucket[5m])) by (le))` | Seconds (`s`) |
| **Retrieval Stage Latency Breakdown** | Time Series | `sum(rate(rag_retrieval_duration_seconds_sum[1m])) by (stage) / sum(rate(rag_retrieval_duration_seconds_count[1m])) by (stage)` | Seconds (`s`) per stage |
| **Chunks Retrieved per Query** | Time Series | `sum(rate(rag_retrieved_chunks_total[1m])) / sum(rate(rag_queries_total{status="success"}[1m]))` | Chunks count |
| **Dense vs Sparse Retrieval Latency** | Time Series | `sum(rate(rag_retrieval_duration_seconds_sum{stage=~"dense|bm25"}[1m])) by (stage)` | Seconds (`s`) |

---

### Section C — LLM & Generation Monitoring

| Panel Title | Visual Type | PromQL Query | Unit / Range |
| :--- | :--- | :--- | :--- |
| **LLM Inference Latency** | Time Series | `histogram_quantile(0.95, sum(rate(llm_generation_duration_seconds_bucket[5m])) by (le))` | Seconds (`s`) |
| **Tokens Generated per Second** | Time Series | `sum(rate(llm_response_tokens_total[1m]))` | Tokens / second (`tps`) |
| **Generation Output Character Length** | Time Series | `sum(rate(llm_response_characters_sum[1m])) / sum(rate(llm_response_characters_count[1m]))` | Characters count |
| **Active LLM Provider** | Stat | `count(llm_generation_duration_seconds_count{provider="llama_cpp"})` | Label indicator |

---

### Section D — Infrastructure & Container Resources

| Panel Title | Visual Type | PromQL Query | Unit / Range |
| :--- | :--- | :--- | :--- |
| **Backend Container CPU Utilization** | Gauge / Graph | `sum(rate(container_cpu_usage_seconds_total{name="rvce-backend"}[1m])) * 100` | Percent (`%`) |
| **Host System CPU Utilization** | Gauge | `100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)` | Percent (`%`) |
| **Backend Container Memory Usage** | Gauge | `container_memory_working_set_bytes{name="rvce-backend"}` | Bytes (`iec`) |
| **Host System Memory Usage** | Gauge | `node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes` | Bytes (`iec`) |
| **Container Memory vs Limit** | Bar Gauge | `container_memory_usage_bytes{name=~"rvce.*"} / container_spec_memory_limit_bytes{name=~"rvce.*"} * 100` | Percent (`%`) |
| **Disk Space Utilization** | Stat | `100 - (node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} * 100)` | Percent (`%`) |

---

### Section E — Error & Health Monitoring

| Panel Title | Visual Type | PromQL Query | Unit / Range |
| :--- | :--- | :--- | :--- |
| **HTTP 4xx Client Errors** | Time Series | `sum(rate(http_requests_total{status=~"4.."}[1m]))` | Errors / second |
| **HTTP 5xx Server Errors** | Time Series | `sum(rate(http_requests_total{status=~"5.."}[1m]))` | Errors / second |
| **RAG Generation Failures** | Stat | `sum(rag_queries_total{status="error"})` | Total failure count |
| **Prometheus Target Health** | Table / Stat | `up` | Health state per job |

---

## 3. Maintenance & Customization

The dashboard JSON can be exported directly from Grafana UI or updated via file at `monitoring/grafana/dashboards/rvce_mlops_monitoring.json`. Grafana automatically detects updates on reload without container teardown.
