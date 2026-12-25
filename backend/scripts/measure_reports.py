"""Measures the response time of POST /reports against its target: under 200 ms at the 95th percentile.

It files real reports, so run it on a development or test stack only:

    REPORT_EMAIL=... REPORT_PASSWORD=... python scripts/measure_reports.py [base URL] [requests] [parallel]
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

base = sys.argv[1] if len(sys.argv) > 1 else "http://api:8000/api/v1"
total = int(sys.argv[2]) if len(sys.argv) > 2 else 500
parallel = int(sys.argv[3]) if len(sys.argv) > 3 else 10

with httpx.Client(timeout=30, limits=httpx.Limits(max_keepalive_connections=parallel)) as client:
    account = {"email": os.environ["REPORT_EMAIL"], "password": os.environ["REPORT_PASSWORD"]}
    login = client.post(f"{base}/auth/login", json=account).raise_for_status().json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    def send(_: int) -> float:
        start = time.perf_counter()
        body = {"kind": "outage", "utility_type": "electricity"}
        client.post(f"{base}/reports", headers=headers, json=body).raise_for_status()
        return (time.perf_counter() - start) * 1000

    with ThreadPoolExecutor(parallel) as pool:
        times = sorted(pool.map(send, range(total)))

p95 = times[int(total * 0.95) - 1]
print(f"{total} reports, {parallel} at a time")
print(f"median {times[total // 2]:.1f} ms, p95 {p95:.1f} ms, max {times[-1]:.1f} ms")
sys.exit(p95 >= 200)
