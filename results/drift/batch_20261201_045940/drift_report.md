# Controlled 3-Phase River Drift Detection Report

- **Batch ID:** `batch_20261201_045940`
- **Timestamp (UTC):** `2026-12-01T05:01:21.316290+00:00`
- **Dataset Version:** `1.0.0`
- **API Endpoint Used:** `http://127.0.0.1:8000/retrieve` (Live Qdrant + BM25 + Exact Entity + RRF)
- **Total Queries Processed:** `120`
- **Total Drift Events Flagged (Honest River Output):** `4`
- **Detector Observations:** ADWIN=`720`, KSWIN=`480`

## Phase-by-Phase Summary

| Phase | Traffic Type | Synthetic | Queries | Drift Events | Mean Word Len | Mean Char Len | Mean Entity Count | Mean Retrieval Latency (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `baseline` | `baseline` | `False` | 40 | 0 | 21.30 | 137.2 | 1.00 | 0.7192 |
| `normal_replay` | `normal_replay` | `False` | 40 | 0 | 21.30 | 137.2 | 1.00 | 0.3843 |
| `drift_simulation` | `drift_simulation` | `True` | 40 | 4 | 53.55 | 397.1 | 2.00 | 1.1781 |

## Detected Drift Events (Unmodified River ADWIN / KSWIN)

| # | Phase | Query ID | Feature | Detector | Obs # | Value |
|---:|---|---|---|---|---:|---:|
| 1 | `drift_simulation` | `SQ007` | `keyword_count` | `KSWIN` | 87 | 56.0 |
| 2 | `drift_simulation` | `SQ016` | `query_char_len` | `ADWIN` | 96 | 395.0 |
| 3 | `drift_simulation` | `SQ016` | `query_word_len` | `ADWIN` | 96 | 52.0 |
| 4 | `drift_simulation` | `SQ023` | `category_index` | `KSWIN` | 103 | 1.0 |

## Detector Final State

| Feature | Detector | Total Observations | Drift Count | Status | Last Value |
|---|---|---:|---:|---|---:|
| `query_char_len` | `ADWIN` | 120 | 1 | `nominal` | 389.0 |
| `query_word_len` | `ADWIN` | 120 | 1 | `nominal` | 50.0 |
| `retrieval_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.577 |
| `context_assembly_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.0 |
| `llm_generation_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.0 |
| `total_query_latency_seconds` | `ADWIN` | 120 | 0 | `nominal` | 0.577 |
| `retrieved_chunks_count` | `KSWIN` | 120 | 0 | `nominal` | 5.0 |
| `entity_count` | `KSWIN` | 120 | 0 | `nominal` | 2.0 |
| `keyword_count` | `KSWIN` | 120 | 1 | `nominal` | 51.0 |
| `category_index` | `KSWIN` | 120 | 1 | `nominal` | 0.0 |

## Methodology & Honesty Notes

- **Baseline (Phase A)** established initial statistical distributions using the 40 verified campus benchmark questions.
- **Normal Replay (Phase B)** replayed the exact same 40 verified questions to check stability under repeated normal traffic.
- **Controlled Drift Simulation (Phase C)** submitted 40 clearly labelled synthetic multi-part campus queries (`is_synthetic=true`) within the RVCE domain.
- River ADWIN and KSWIN detectors ran unmodified on live retrieval features; no drift alerts were artificially forced or suppressed.
- Isolated detector state prevented benchmark/simulation batches from contaminating live production drift telemetry.
