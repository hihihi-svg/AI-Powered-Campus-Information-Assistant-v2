# Controlled 3-Phase River Drift Detection Report

- **Experiment / Batch ID:** `exp_e2e_20261201_v2`
- **Timestamp (UTC):** `2026-12-01T07:24:08.607994+00:00`
- **Dataset Version:** `1.0.0`
- **Backend Endpoint Used:** `http://127.0.0.1:8000/drift/observe` (In-Process Live Hybrid Retrieval + River ADWIN/KSWIN + Prometheus)
- **Total Queries Processed:** `120`
- **Total Drift Events Flagged (Honest River Output):** `4`
- **Detector Observations:** ADWIN=`720`, KSWIN=`480`

## Phase-by-Phase Summary

| Phase | Traffic Type | Synthetic | Queries | Drift Events | Mean Word Len | Mean Char Len | Mean Entity Count | Mean Retrieval Latency (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `baseline` | `baseline` | `False` | 40 | 0 | 21.30 | 137.2 | 1.00 | 0.8152 |
| `normal_replay` | `normal_replay` | `False` | 40 | 0 | 21.30 | 137.2 | 1.00 | 0.7094 |
| `drift_simulation` | `drift_simulation` | `True` | 40 | 4 | 53.55 | 397.1 | 2.00 | 1.3017 |

## Detected Drift Events (Unmodified In-Process River ADWIN / KSWIN)

| # | Phase | Query ID | Feature | Detector | Obs # | Value |
|---:|---|---|---|---|---:|---:|
| 1 | `drift_simulation` | `SQ008` | `keyword_count` | `KSWIN` | 88 | 60.0 |
| 2 | `drift_simulation` | `SQ016` | `query_char_len` | `ADWIN` | 96 | 395.0 |
| 3 | `drift_simulation` | `SQ016` | `query_word_len` | `ADWIN` | 96 | 52.0 |
| 4 | `drift_simulation` | `SQ017` | `category_index` | `KSWIN` | 97 | 2.0 |

## Detector Final State (Live Backend `/drift/status`)

| Feature | Detector | Total Observations | Drift Count | Status | Last Value |
|---|---|---:|---:|---|---:|
| `query_char_len` | `ADWIN` | 120 | 1 | `nominal` | 389.0 |
| `query_word_len` | `ADWIN` | 120 | 1 | `nominal` | 50.0 |
| `retrieval_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.5666475296020508 |
| `context_assembly_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.0 |
| `llm_generation_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.0 |
| `total_query_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.5666475296020508 |
| `retrieved_chunks_count` | `KSWIN` | 120 | 0 | `nominal` | 5.0 |
| `entity_count` | `KSWIN` | 120 | 0 | `nominal` | 2.0 |
| `keyword_count` | `KSWIN` | 120 | 1 | `nominal` | 51.0 |
| `category_index` | `KSWIN` | 120 | 1 | `nominal` | 0.0 |

## Methodology & Honesty Notes

- Every observation ran inside the live FastAPI Uvicorn process via `POST /drift/observe`, updating the exact River ADWIN/KSWIN detectors and Prometheus registry scraped by Grafana.
- **Baseline (Phase A)** established initial statistical distributions using 40 verified campus benchmark questions.
- **Normal Replay (Phase B)** replayed the same 40 verified questions to verify stationary behavior without false drift.
- **Controlled Drift Simulation (Phase C)** submitted 40 clearly labelled synthetic shifted campus queries (`is_synthetic=true`).
- River ADWIN and KSWIN ran unmodified; zero drift events or Prometheus counters were fabricated or hardcoded.
