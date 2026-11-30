# Phase 3 MLOps — River-Based Online Drift Detection
## RVCE Campus Information Assistant

This document details the online streaming drift detection system implemented for the AI-Powered Campus Information Assistant using the **River** machine learning library.

---

## 1. What is River?

**River** is an open-source Python library dedicated to online (streaming) machine learning and incremental statistical learning. Unlike batch-oriented frameworks (such as Evidently AI or scikit-learn) that require buffering large data tables or training historical reference frames, River operates in an event-by-event streaming paradigm:
- Every observation is processed sequentially with $O(1)$ constant time complexity.
- Memory consumption is strictly bounded.
- Algorithms adapt to data stream dynamics on the fly without waiting for batch windows or external scheduled jobs.

---

## 2. Why River Was Selected Instead of Evidently AI

| Evaluation Dimension | River (Implemented) | Evidently AI |
| :--- | :--- | :--- |
| **Execution Paradigm** | True streaming, event-by-event online statistical tests | Batch-oriented snapshot comparisons |
| **Inference Latency Overhead**| **< 0.5 ms per query**; instant incremental updates | High; requires batch aggregation & report generation |
| **Resource Consumption** | Negligible CPU (<0.1%) & bounded memory (<5 MB RAM) | High RAM requirements to buffer historical dataframes |
| **Infrastructure Footprint** | Pure Python library, zero external daemons or services | Requires UI server, database backend, or HTML rendering |
| **Real-time Alerting** | Flags drift on the exact request where the distribution shifts | Alerts delayed until batch job runs |
| **Hardware Fit** | Ideal for CPU-constrained, local deployment | Heavy for local 16 GB host shared with local LLM |

---

## 3. Online Drift Detection Concepts

In real-world RAG applications, data streams experience statistical shifts over time:
1. **User Behavior Drift:** Queries evolve from concise keywords to lengthy conversational essays or multi-part prompts.
2. **System Performance Degradation:** Concurrency contention, vector index growth, or hardware throttling increases sub-stage latency.
3. **Retrieval Distribution Shifts:** Algorithmic parameter changes or seasonal academic cycles alter the distribution of retrieved chunks and detected campus entities.

> [!NOTE]
> **Statistical Drift vs. Model Accuracy:** Statistical distribution shift in query length, latency, or retrieval count indicates operational changes in traffic patterns or system health. It does **not** automatically prove semantic drift or generation inaccuracy. It acts as an early-warning telemetry trigger for operational awareness and scheduled evaluation.

---

## 4. Algorithms Used: ADWIN & KSWIN

We combine two complementary statistical change detectors:

### A. ADWIN (Adaptive Windowing)
- **Mathematical Foundation:** Maintains a dynamic sliding window of real values. When two sub-windows exhibit a difference in means that exceeds Hoeffding's bound ($\epsilon_{cut} = \sqrt{\frac{1}{2m} \ln \frac{4}{\delta}}$), statistical drift is declared with confidence $1 - \delta$, and older observations are dropped.
- **Assignment:** Continuous variables with near-normal or unbounded numerical distributions:
  - `query_char_len`: Character length of incoming user queries.
  - `query_word_len`: Word count of user queries.
  - `retrieval_latency_seconds`: Duration of dense + sparse retrieval.
  - `context_assembly_latency_seconds`: Document expansion and deduplication latency.
  - `llm_generation_latency_seconds`: Inference execution duration of local Qwen model.
  - `total_query_latency_seconds`: End-to-end request duration.

### B. KSWIN (Kolmogorov-Smirnov Windowing)
- **Mathematical Foundation:** Employs a fixed sliding window ($\Psi$) of size $n$, partitioned into a reference sample $W$ and the most recent sample $R$ of size $r$. It computes the non-parametric two-sample Kolmogorov-Smirnov test statistic ($D = \sup_x |F_R(x) - F_W(x)|$). If the distance exceeds the critical boundary based on significance $\alpha$, drift is flagged.
- **Assignment:** Discrete, bounded, or multi-modal features where distribution shape shifts without necessarily shifting the mean:
  - `retrieved_chunks_count`: Count of context chunks assembled per query.
  - `entity_count`: Count of recognized campus entities (departments, administrators).
  - `keyword_count`: Count of BM25 token keywords extracted.
  - `category_index`: Numerical category representation (0.0=General, 1.0=Placements, 2.0=Admissions, 3.0=Examinations, 4.0=Academics).

---

## 5. Architecture & Data Flow

```mermaid
flowchart TD
    UserQuery["Incoming User Query<br/>(/query)"] --> Pipeline["Hybrid RAG Pipeline<br/>(Retrieval + Local Generation)"]
    Pipeline --> Answer["Grounded Answer Response"]

    Pipeline --> Extractor["Privacy-Safe Feature Extractor<br/>(extract_query_features)"]
    Extractor --> Features["10 Numerical Dimensions<br/>(Zero PII / Zero Text)"]

    Features --> RiverEngine["RiverDriftMonitor<br/>(ADWIN + KSWIN)"]
    RiverEngine --> StateStore["Local Persistence<br/>(drift_state.json & drift_events.jsonl)"]

    RiverEngine --> PromMetrics["Prometheus Client<br/>(rag_drift_* metrics)"]
    PromMetrics --> PromServer["Prometheus Server (:9090)<br/>(15s scrape interval)"]
    PromServer --> Grafana["Grafana Dashboard (:3000)<br/>(Section F: Online Drift Detection)"]

    RiverEngine --> DriftEndpoints["REST API Endpoints<br/>(/drift/status, /drift/events, /drift/metrics)"]
```

---

## 6. Monitored Features Dictionary

All monitored features are strictly numeric floats. Raw query text, student names, USNs, and email bodies are never stored:

| Feature Identifier | Statistical Type | Detector | Calibration Config | Description |
| :--- | :--- | :--- | :--- | :--- |
| `query_char_len` | Continuous | ADWIN | `delta: 0.002` | Query length in characters |
| `query_word_len` | Continuous | ADWIN | `delta: 0.002` | Query length in whitespace-split words |
| `retrieval_latency_seconds` | Continuous | ADWIN | `delta: 0.005` | Dense + sparse retrieval execution duration |
| `context_assembly_latency_seconds` | Continuous | ADWIN | `delta: 0.005` | Graph expansion & deduplication duration |
| `llm_generation_latency_seconds` | Continuous | ADWIN | `delta: 0.005` | Local GGUF generation duration |
| `total_query_latency_seconds` | Continuous | ADWIN | `delta: 0.005` | Total end-to-end request latency |
| `retrieved_chunks_count` | Discrete | KSWIN | `window: 50, stat: 20, alpha: 0.005` | Context chunks assembled |
| `entity_count` | Discrete | KSWIN | `window: 50, stat: 20, alpha: 0.005` | Recognized campus entities |
| `keyword_count` | Discrete | KSWIN | `window: 50, stat: 20, alpha: 0.005` | Alphanumeric tokens extracted |
| `category_index` | Discrete (Ordinal)| KSWIN | `window: 50, stat: 20, alpha: 0.005` | Institutional topic category (0.0 to 4.0) |

---

## 7. Prometheus Metrics

The drift module exposes the following metrics at `http://localhost:8000/metrics`:

- `rag_drift_observations_total{detector, feature, environment}`: Counter tracking total features ingested.
- `rag_drift_detected_total{detector, feature, environment}`: Counter tracking drift events flagged.
- `rag_drift_detector_status{detector, feature}`: Gauge representing status (`1.0` = nominal, `0.0` = drift declared).
- `rag_drift_feature_value{feature}`: Gauge exposing the most recent numerical observation.
- `rag_drift_last_detection_timestamp{detector, feature}`: Gauge recording the Unix epoch of the last drift event.
- `rag_drift_detector_errors_total{detector}`: Counter tracking internal detector update errors.

---

## 8. API Endpoints

- `GET /drift/status`: Real-time operational status, observation counts, window sizes, and detector health.
- `GET /drift/events?limit=50`: Recent statistical drift events including timestamps, feature values, and experiment IDs.
- `GET /drift/metrics`: Summary of observation volume and drift counts per feature.
- `POST /drift/reset`: Resets all detectors and clears persisted state (`{"confirm": true}`).
- `POST /drift/simulation`: Triggers controlled synthetic baseline and drift streams for validation (`{"scenario": "query_length_drift", "warmup_steps": 30, "drift_steps": 40}`).

---

## 9. Failure Isolation & Thread Safety

- **Non-blocking Execution:** Feature extraction and River detector updates execute in sub-millisecond time (< 0.5 ms).
- **Graceful Error Handling:** Any exception encountered during drift detection is caught, logged, increments `rag_drift_detector_errors_total`, and **never** raises to break the main `/query` response.
- **Concurrency Safety:** Updates are guarded by `threading.Lock` across multi-threaded Uvicorn workers.
- **State Persistence:** Rolling counters and events are saved atomically to `data/monitoring/drift/drift_state.json` and `drift_events.jsonl`.
