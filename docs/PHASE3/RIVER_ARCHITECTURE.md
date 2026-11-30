# River Drift Architecture & Pipeline Lifecycle
## RVCE Campus Information Assistant

This document details the systems architecture, component interactions, and state lifecycle of the River online drift detection system.

---

## 1. System Topology & Telemetry Flow

The drift monitoring module functions as an embedded telemetry observer wired directly into the FastAPI request lifecycle and the Prometheus scraping pipeline:

```mermaid
flowchart TD
    subgraph Client["Client Tier"]
        Browser["User Browser / Streamlit"]
    end

    subgraph App["FastAPI Backend (rvce-backend:8000)"]
        Router["/query Endpoint"]
        Retriever["HybridRetriever (Dense + BM25)"]
        Generator["LLMAnswerGenerator (llama.cpp)"]
        
        Extractor["Feature Extractor<br/>(extract_query_features)"]
        Monitor["RiverDriftMonitor<br/>(ADWIN + KSWIN)"]
        
        Persist["DriftPersistenceManager<br/>(data/monitoring/drift/)"]
        PromMetrics["Prometheus Client Metrics<br/>(rag_drift_*)"]
        MetricsEndpoint["/metrics HTTP Endpoint"]
        DriftEndpoints["/drift/* HTTP Endpoints"]

        Router --> Retriever --> Generator
        Generator --> Extractor
        Extractor --> Monitor
        Monitor --> Persist
        Monitor --> PromMetrics
        PromMetrics --> MetricsEndpoint
        Monitor --> DriftEndpoints
    end

    subgraph Monitoring["Observability Tier"]
        Prometheus["Prometheus Server (:9090)<br/>Scrapes /metrics every 15s"]
        Grafana["Grafana Dashboard (:3000)<br/>SECTION F: Online Drift Detection"]
        
        Prometheus -->|Scrape| MetricsEndpoint
        Grafana -->|PromQL| Prometheus
    end

    Browser -->|POST /query| Router
```

---

## 2. Ingestion & Statistical Testing Lifecycle

For every RAG request handled by `/query`:

1. **Request Completion:** Hybrid retrieval and local Qwen GGUF inference complete, recording execution timestamps and retrieved chunks.
2. **Feature Extraction:** `extract_query_features` computes 10 bounded numerical dimensions. No text strings, emails, or names are retained.
3. **Observation Ingestion:** Features are passed to `RiverDriftMonitor.observe()`:
   - For continuous metrics (`query_char_len`, `latencies`), **ADWIN** splits its sliding window and evaluates Hoeffding's bound against sub-window variance.
   - For count/categorical metrics (`retrieved_chunks_count`, `entity_count`, `category_index`), **KSWIN** evaluates the Kolmogorov-Smirnov distance between reference window $W$ and sliding sample $R$.
4. **Drift Event Handling:**
   - If change is detected:
     - `rag_drift_detected_total{detector, feature}` is incremented.
     - `rag_drift_detector_status{detector, feature}` is flagged.
     - Event payload is appended to `data/monitoring/drift/drift_events.jsonl`.
   - If nominal:
     - `rag_drift_detector_status{detector, feature}` reports `1.0`.
5. **Atomic State Checkpointing:** Every 10 observations or immediately upon a drift event, detector counters and statistics are written atomically to `data/monitoring/drift/drift_state.json`.

---

## 3. Data Protection & Privacy Architecture

The drift detection module enforces strict institutional privacy:
- **No Raw Text Persistence:** User prompts and institutional emails never enter the drift state files.
- **No High-Cardinality Labels:** Prometheus metric labels are strictly bounded to `detector` (`ADWIN`, `KSWIN`), `feature` (10 fixed names), and `environment` (`production`, `test`).
- **Discrete Topic Encoding:** Instead of logging query topics as raw strings, queries are encoded into fixed numeric category floats (`0.0` to `4.0`).
