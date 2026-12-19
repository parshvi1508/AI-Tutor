"""Load test for the AI Tutor API (spec 10.2).

Usage:
    locust -f locustfile.py --host http://localhost:8000
Scenarios: run with -u 10 / -u 50 / -u 100 to cover the 10/50/100 concurrent
user cases from the spec, and read p50/p95/p99 latency plus error rate and
throughput off the Locust web UI or --headless --csv output.
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, task

DOCUMENT_ID = os.environ.get("LOCUST_DOCUMENT_ID", "")

SAMPLE_QUERIES = [
    "What is the main idea of this chapter?",
    "Explain photosynthesis",
    "Compare mitosis and meiosis",
    "What is the relationship between supply and demand?",
    "Define entropy",
]


class TutorUser(HttpUser):
    wait_time = between(1, 3)

    @task(5)
    def health(self):
        self.client.get("/v1/health", name="/v1/health")

    @task(3)
    def list_documents(self):
        self.client.get("/v1/documents", name="/v1/documents")

    @task(10)
    def query(self):
        if not DOCUMENT_ID:
            return
        self.client.post(
            "/v1/query",
            json={"document_id": DOCUMENT_ID, "query": random.choice(SAMPLE_QUERIES), "top_k": 5},
            name="/v1/query",
        )
