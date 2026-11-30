# River Online Drift Detection — Test & Validation Report
## RVCE Campus Information Assistant

**Execution Date:** 2026-12-01  
**Environment:** Docker Linux (`rvce-backend:8000`, `rvce-prometheus:9090`, `rvce-grafana:3000`)  
**Test Framework:** Pytest 9.2.0, River 0.27.0, Prometheus Client 0.21.0  

---

## 1. Automated Test Suite Results

The comprehensive test suite at [`tests/test_river_drift.py`](file:///C:/Users/lalan/Desktop/Campus%20Info%20Assistant/tests/test_river_drift.py) was executed inside the production backend container (`rvce-backend`):

```text
tests/test_river_drift.py::test_feature_extraction_privacy_and_values PASSED [ 11%]
tests/test_river_drift.py::test_detector_initialization PASSED           [ 22%]
tests/test_river_drift.py::test_normal_traffic_no_drift PASSED           [ 33%]
tests/test_river_drift.py::test_adwin_controlled_drift_detection PASSED  [ 44%]
tests/test_river_drift.py::test_kswin_controlled_drift_detection PASSED  [ 55%]
tests/test_river_drift.py::test_state_persistence_and_restart_recovery PASSED [ 66%]
tests/test_river_drift.py::test_concurrent_observation_safety PASSED     [ 77%]
tests/test_river_drift.py::test_failure_isolation PASSED                 [ 88%]
tests/test_river_drift.py::test_fastapi_drift_endpoints PASSED           [100%]

======================== 9 passed, 2 warnings in 26.95s ========================
```

### Coverage Highlights:
- **Privacy Assurance:** Verified that feature vectors contain zero text fields or raw query fragments.
- **Detector Registration:** All 10 features initialized (6 ADWIN, 4 KSWIN) in nominal status.
- **Normal Traffic Stability:** 50 consecutive normal baseline observations resulted in **0 false positive drift alarms** (0.0% false positive rate).
- **ADWIN Sensitivity:** Successfully detected query length distribution shift from mean 48 to mean 350 within 40 observations.
- **KSWIN Sensitivity:** Successfully detected retrieved chunk count distribution shift from mean 3 to mean 15 at observation step 11.
- **Persistence & Recovery:** Verified that observation counters and drift statistics survive simulated backend restarts.
- **Thread Concurrency:** 4 worker threads submitting concurrent observations completed with zero race conditions or state corruption.
- **Fault Tolerance:** Malformed / NaN inputs were safely handled without raising unhandled exceptions or disrupting RAG response generation.

---

## 2. Controlled Drift Simulation Experiments

Live controlled experiments were executed against the running backend via `POST /drift/simulation`:

### Experiment 1: Query Length Distribution Shift (ADWIN)
- **Scenario:** `query_length_drift`
- **Warmup Observations:** 30 samples ($\mu=48.0, \sigma=12.0$)
- **Drift Stream Observations:** 50 samples ($\mu=240.0, \sigma=35.0$)
- **Target Feature:** `query_char_len`
- **Target Detector:** ADWIN (`delta=0.002`)
- **False Positives During Warmup:** 0
- **Drift Detected:** **YES (`target_drift_detected: true`)**
- **Observed Events:**
  - `query_char_len` flagged at step 128 (mean: 243.56 characters)
  - `query_word_len` flagged at step 128 (mean: 24.09 words)

### Experiment 2: Retrieval Chunk Distribution Shift (KSWIN)
- **Scenario:** `retrieval_chunks_drift`
- **Warmup Observations:** 50 samples ($\mu=3.0, \sigma=0.5$)
- **Drift Stream Observations:** 40 samples ($\mu=14.0, \sigma=2.0$)
- **Target Feature:** `retrieved_chunks_count`
- **Target Detector:** KSWIN (`window_size=50, stat_size=20, alpha=0.005`)
- **False Positives During Warmup:** 0
- **Drift Detected:** **YES**
- **Detection Delay:** 11 observations after shift injection

---

## 3. Prometheus & Grafana Verification

1. **Prometheus Scraping:** Verified that Prometheus scrapes `rag_drift_*` metrics from `http://rvce-backend:8000/metrics`.
   - `rag_drift_observations_total`: Populated across all 10 features.
   - `rag_drift_detected_total`: Incremented to `2` during simulation tests.
   - `rag_drift_detector_status`: Exposes `1.0` (nominal) and `0.0` (drift declared).
2. **Grafana Dashboard:** Extended [`monitoring/grafana/dashboards/rvce_mlops_monitoring.json`](file:///C:/Users/lalan/Desktop/Campus%20Info Assistant/monitoring/grafana/dashboards/rvce_mlops_monitoring.json) with `SECTION F: Online Drift Detection – River` containing 11 panels.
   - Verified that all panels render without PromQL syntax errors.

---

## 4. Known Limitations & Future Work

1. **Univariate Isolation:** ADWIN and KSWIN monitor features univariately. Multi-dimensional correlation drift (e.g., query length remaining constant while embedding semantic distribution rotates) is not captured by univariate tests alone.
2. **Cold-Start Sensitivity:** KSWIN requires at least `window_size` (50) observations to populate its reference window before statistical tests become valid.
3. **Future Extension:** When larger multi-lingual corpora are introduced, online embedding centroid tracking (e.g. streaming k-means or cosine centroid distance via River) can complement univariate structural metrics.
