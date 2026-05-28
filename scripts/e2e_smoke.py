from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "http://127.0.0.1:8765"
RUN_ID_RE = re.compile(r'data-run-id="(?P<run_id>\d+)"')


SCENARIOS = [
    {
        "name": "matched_existing_incident",
        "payload": {
            "customer_name": "Ava N.",
            "account_id": "ACC-20491",
            "area": "Parramatta",
            "service_type": "Mobile Data",
            "priority": "P1",
            "description": "Customer reports intermittent mobile data outage and unstable signal since 09:10 with repeated session drops across the Parramatta CBD area.",
            "latitude": "-33.8150",
            "longitude": "151.0011",
        },
        "expected_disposition": "matched_existing_incident",
        "expected_artifacts": {"customer_update", "support_playbook"},
        "expected_escalations": 1,
        "expected_notifications": 1,
    },
    {
        "name": "new_network_issue_suspected",
        "payload": {
            "customer_name": "Leo P.",
            "account_id": "ACC-11882",
            "area": "Newcastle",
            "service_type": "Home Broadband",
            "priority": "P1",
            "description": "Multiple households report broadband instability and large latency spikes across Newcastle this morning.",
            "latitude": "-32.9283",
            "longitude": "151.7817",
        },
        "expected_disposition": "new_network_issue_suspected",
        "expected_artifacts": {"noc_escalation", "status_page_draft"},
        "expected_escalations": 2,
        "expected_notifications": 2,
    },
    {
        "name": "needs_support_followup",
        "payload": {
            "customer_name": "Mina T.",
            "account_id": "ACC-77810",
            "area": "Chatswood",
            "service_type": "Home Broadband",
            "priority": "P3",
            "description": "Customer reports a single-premise home broadband issue with slow speeds but no neighborhood-wide symptoms.",
            "latitude": "-33.7966",
            "longitude": "151.1837",
        },
        "expected_disposition": "needs_support_followup",
        "expected_artifacts": {"support_playbook", "customer_update"},
        "expected_escalations": 1,
        "expected_notifications": 1,
    },
]


def wait_for_server(client: httpx.Client, timeout_seconds: float = 15.0) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            response = client.get(f"{BASE_URL}/login")
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError("Server did not become ready in time")


def login(client: httpx.Client) -> None:
    response = client.post(
        f"{BASE_URL}/login",
        data={"email": "demo@signaldesk.ai", "password": "demo123"},
        follow_redirects=False,
    )
    if response.status_code != 303:
        raise RuntimeError(f"Login failed with status {response.status_code}")


def submit_ticket(client: httpx.Client, payload: dict[str, str]) -> tuple[int, int]:
    response = client.post(f"{BASE_URL}/tickets", data=payload, follow_redirects=False)
    if response.status_code != 303:
        raise RuntimeError(f"Ticket creation failed with status {response.status_code}")
    location = response.headers["location"]
    ticket_id = int(location.rsplit("/", 1)[-1])
    detail = client.get(f"{BASE_URL}{location}")
    match = RUN_ID_RE.search(detail.text)
    if not match:
        raise RuntimeError("Could not locate run ID on incident page")
    return ticket_id, int(match.group("run_id"))


def wait_for_run(client: httpx.Client, run_id: int, timeout_seconds: float = 30.0) -> dict:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        response = client.get(f"{BASE_URL}/api/runs/{run_id}")
        response.raise_for_status()
        payload = response.json()
        if payload["run"]["status"] == "completed":
            return payload
        time.sleep(0.5)
    raise RuntimeError(f"Run {run_id} did not complete in time")


def assert_scenario(payload: dict, scenario: dict) -> None:
    disposition = payload["run"]["disposition"]
    artifact_types = {artifact["artifact_type"] for artifact in payload["artifacts"]}
    if disposition != scenario["expected_disposition"]:
        raise AssertionError(f"{scenario['name']}: expected disposition {scenario['expected_disposition']}, got {disposition}")
    if artifact_types != scenario["expected_artifacts"]:
        raise AssertionError(f"{scenario['name']}: expected artifacts {scenario['expected_artifacts']}, got {artifact_types}")
    if len(payload["escalations"]) != scenario["expected_escalations"]:
        raise AssertionError(
            f"{scenario['name']}: expected {scenario['expected_escalations']} escalations, got {len(payload['escalations'])}"
        )
    if len(payload["notifications"]) != scenario["expected_notifications"]:
        raise AssertionError(
            f"{scenario['name']}: expected {scenario['expected_notifications']} notifications, got {len(payload['notifications'])}"
        )
    step_keys = {step["step_key"] for step in payload["steps"]}
    expected_steps = {"correlation", "network", "history", "change", "impact", "decision", "codex", "notify"}
    missing = expected_steps - step_keys
    if missing:
        raise AssertionError(f"{scenario['name']}: missing expected steps {sorted(missing)}")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "e2e_smoke.db"
        env = os.environ.copy()
        env["DATABASE_PATH"] = str(db_path)
        env["DEMO_MODE"] = "true"

        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8765",
            ],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        try:
            with httpx.Client(follow_redirects=True, timeout=10.0) as client:
                wait_for_server(client)
                login(client)
                for scenario in SCENARIOS:
                    _, run_id = submit_ticket(client, scenario["payload"])
                    payload = wait_for_run(client, run_id)
                    assert_scenario(payload, scenario)
                    print(f"[ok] {scenario['name']} -> {payload['run']['disposition']}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    main()
