# CPU Utilization Benchmark & Verification Report — RVCE Campus Assistant

**Date:** 2026-11-30  
**Target Environment:** Docker Engine on Windows Host (12-core host, 16 GB RAM)  
**Evaluated Containers:** `rvce-backend` (FastAPI + llama.cpp + Qdrant + FastEmbed)  

---

## 1. Before vs After Comparison Matrix

| Measurement / Metric | Baseline (Before Optimization) | Post-Optimization (`cpus: 6.0`) | Improvement Factor |
| :--- | :--- | :--- | :--- |
| **Peak Observed CPU Utilization** | **1,869.32%** | **361.21%** | **80.7% Reduction** (4.17x lower CPU load) |
| **Sustained Inference CPU** | ~1,100% – 1,800% | **208% – 225%** | **~85% Reduction** |
| **Idle CPU Utilization** | ~15% – 25% (thread spin-wait) | **0.35% – 0.38%** | **98.4% Idle CPU Reduction** |
| **BM25 Retrieval Latency (100 queries avg)**| **87.85 ms** | **19.45 ms** | **77.86% Faster (4.52x speedup)** |
| **BM25 Top-20 Ranking Agreement** | 100.0% | **100.0% (100 / 100)** | **100% Equivalent (Score Diff: 0.0)** |
| **Single-Query Capacity Guard** | None (Requests thrashed threads) | **Bounded Semaphore (HTTP 429)** | Prevents CPU starvation |
| **Vector Index Points (Qdrant)** | 10,009 | **10,009** | **100% Intact** |
| **Model Quality & Quantization** | Qwen 2.5 1.5B Q4_K_M GGUF | Qwen 2.5 1.5B Q4_K_M GGUF | **Preserved (No model degradation)** |

---

## 2. In-Depth BM25 Equivalence Test Results

A full 100-query validation suite was executed against the entire 21,196 chunk campus dataset, comparing the original linear scanning BM25 retriever against the new inverted index retriever:

```text
==================================================
 BM25 VALIDATION REPORT (100 REPRESENTATIVE QUERIES)
==================================================
Total Queries Tested:            100
Exact Top-20 Ranking Agreement:  100.00% (100/100)
Recall@5 Agreement:              100.00%
Recall@10 Agreement:             100.00%
Recall@20 Agreement:             100.00%
Maximum Score Difference:        0.0000000000e+00
Avg Baseline Latency:            87.85 ms
Avg Inverted Index Latency:      19.45 ms
Latency Reduction:               77.86% (4.52x faster)
==================================================
```

---

## 3. Query Execution Observations

- **Principal Query:**
  - *Query:* "Who is the principal of RVCE?"
  - *Answer Generated:* *"The principal of RVCE is Dr. K.N. Subramanya. This can be determined from the information provided in the context evidence, specifically in the section titled 'Key Executives - RVCE Main'..."*
  - *Peak CPU:* 361.21%
  - *Memory Usage:* 1.69 GiB (well within the 6 GiB container limit)
  - *Result:* Correct, factual, and fully grounded in RVCE canonical website data.

- **CSE Department Query:**
  - *Query:* "What are the CSE department details?"
  - *Answer Generated:* Correctly identified facilities, labs, and research opportunities.
  - *Peak CPU:* 212.03%
  - *Result:* Clean 200 OK.

- **Clubs Query:**
  - *Query:* "What clubs are available at RVCE?"
  - *Answer Generated:* Successfully generated context-grounded response.
  - *Peak CPU:* 215.16%
  - *Result:* Clean 200 OK.

---

## 4. Conclusion & Operational Recommendation

1. **Keep `cpus: '6.0'` in `docker-compose.yml`**: It provides maximum stability, bounded latency, and leaves half of the host CPU cores completely free for UI interactions and operating system tasks.
2. **Passive OpenMP Policy**: Retaining `OMP_WAIT_POLICY=PASSIVE` completely eliminated the background CPU drain that previously held the container at high utilization even when idle.
3. **Commit Branch**: All changes are cleanly isolated on the `performance/cpu-optimization` Git branch ready for review.
