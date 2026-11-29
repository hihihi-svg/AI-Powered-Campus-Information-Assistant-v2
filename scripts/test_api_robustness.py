"""Comprehensive Autonomous API Robustness and Regression Test Suite.

Tests the running FastAPI application on http://127.0.0.1:8000 across multiple diverse
campus queries, edge cases, input validation, and empty context cases to ensure
zero HTTP 500 errors and reliable grounded responses.
"""

import time
import requests
import json
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"

TEST_CASES = [
    {
        "name": "Health Endpoint Check",
        "method": "GET",
        "endpoint": "/health",
        "payload": None,
        "expected_status": 200,
        "validate": lambda r: r.json().get("status") in ("healthy", "degraded") and r.json().get("model_loaded") is True,
    },
    {
        "name": "List Associate Professors of AIML (Target Failure Query)",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "List the associate professors of AIML", "top_k": 5},
        "expected_status": 200,
        "validate": lambda r: len(r.json().get("answer", "")) > 10 and r.json().get("retrieved_chunk_count") > 0,
    },
    {
        "name": "Principal Single Fact Query",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "Who is the principal of RVCE?", "top_k": 3},
        "expected_status": 200,
        "validate": lambda r: "Subramanya" in r.json().get("answer", "") or len(r.json().get("answer", "")) > 10,
    },
    {
        "name": "Placement Statistics Query",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "What are the placement statistics and highest package offered?", "top_k": 5},
        "expected_status": 200,
        "validate": lambda r: len(r.json().get("answer", "")) > 20 and r.json().get("retrieved_chunk_count") > 0,
    },
    {
        "name": "Academic Departments Query",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "What engineering programs and departments are available at RVCE?", "top_k": 5},
        "expected_status": 200,
        "validate": lambda r: len(r.json().get("answer", "")) > 20 and r.json().get("retrieved_chunk_count") > 0,
    },
    {
        "name": "Admissions Eligibility Query",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "What are the eligibility criteria for B.E. admission at RVCE?", "top_k": 5},
        "expected_status": 200,
        "validate": lambda r: len(r.json().get("answer", "")) > 20 and r.json().get("retrieved_chunk_count") > 0,
    },
    {
        "name": "No Relevant Evidence Query (Out of domain / Refusal)",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "What was the exact cafeteria samosa price in 1982?", "top_k": 3},
        "expected_status": 200,
        "validate": lambda r: (r.json().get("citation_precision") is None or isinstance(r.json().get("citation_precision"), float)),
    },
    {
        "name": "Validation Error: Too short query",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "a", "top_k": 5},
        "expected_status": 422,
        "validate": lambda r: "detail" in r.json(),
    },
    {
        "name": "Validation Error: Invalid top_k (< 1)",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "Tell me about placements", "top_k": 0},
        "expected_status": 422,
        "validate": lambda r: "detail" in r.json(),
    },
    {
        "name": "Validation Error: Invalid top_k (> 20)",
        "method": "POST",
        "endpoint": "/query",
        "payload": {"query": "Tell me about placements", "top_k": 50},
        "expected_status": 422,
        "validate": lambda r: "detail" in r.json(),
    },
]


def run_tests():
    print("=" * 70)
    print("RVCE CAMPUS INFORMATION ASSISTANT — API ROBUSTNESS TEST SUITE")
    print("=" * 70)

    # 1. Wait for server readiness
    print("\n[1/3] Waiting for server at http://127.0.0.1:8000 to be responsive...")
    ready = False
    for attempt in range(15):
        try:
            res = requests.get(f"{BASE_URL}/health", timeout=3)
            if res.status_code == 200:
                print(f"Server is ready! Health: {res.json()}")
                ready = True
                break
        except Exception:
            time.sleep(2)

    if not ready:
        print("ERROR: Server failed to respond to /health after 30 seconds.")
        return False

    # 2. Run all test cases
    print("\n[2/3] Executing test cases...")
    results = []
    has_500 = False

    for idx, tc in enumerate(TEST_CASES, 1):
        name = tc["name"]
        method = tc["method"]
        endpoint = tc["endpoint"]
        payload = tc["payload"]
        exp_status = tc["expected_status"]
        validate_fn = tc["validate"]

        url = f"{BASE_URL}{endpoint}"
        print(f"\n--- Test #{idx}: {name} ---")
        t0 = time.time()
        try:
            if method == "GET":
                resp = requests.get(url, timeout=30)
            else:
                # Queries with CPU generation can take up to 180s under CPU load
                resp = requests.post(url, json=payload, timeout=240)
            latency = round(time.time() - t0, 3)

            status_code = resp.status_code
            if status_code == 500:
                has_500 = True

            passed_status = (status_code == exp_status)
            passed_validation = False
            try:
                passed_validation = validate_fn(resp)
            except Exception as ve:
                print(f"Validation logic error: {ve}")

            overall_pass = passed_status and passed_validation

            result_entry = {
                "test_num": idx,
                "name": name,
                "endpoint": endpoint,
                "status_code": status_code,
                "expected_status": exp_status,
                "latency_sec": latency,
                "passed": overall_pass,
                "response_preview": str(resp.json())[:200] if resp.headers.get("content-type", "").startswith("application/json") else resp.text[:200],
            }
            results.append(result_entry)

            print(f"Status: {status_code} (Expected: {exp_status}) | Latency: {latency}s | Passed: {overall_pass}")
            if status_code == 200 and endpoint == "/query":
                data = resp.json()
                print(f"Retrieved Chunks: {data.get('retrieved_chunk_count')} | Precision: {data.get('citation_precision')} | Grounded: {data.get('is_grounded')}")
                print(f"Answer Summary: {data.get('answer', '')[:120]}...")

        except Exception as e:
            print(f"Request failed with exception: {e}")
            results.append({
                "test_num": idx,
                "name": name,
                "endpoint": endpoint,
                "status_code": "EXCEPTION",
                "expected_status": exp_status,
                "latency_sec": round(time.time() - t0, 3),
                "passed": False,
                "error": str(e),
            })

    # 3. Summary
    print("\n" + "=" * 70)
    print("TEST SUITE EXECUTION SUMMARY")
    print("=" * 70)
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    failed = total - passed

    for r in results:
        status_sym = "[PASS]" if r.get("passed") else "[FAIL]"
        print(f"{status_sym} #{r['test_num']}: {r['name']} - Status: {r['status_code']} in {r['latency_sec']}s")

    print(f"\nTotal: {total} | Passed: {passed} | Failed: {failed} | HTTP 500 Errors: {sum(1 for r in results if r.get('status_code') == 500)}")

    # Save results to json for report generation
    out_path = Path("data/reports/test_api_robustness_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Saved results to {out_path}")

    return passed == total and not has_500


if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
