from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

TEST_DB = "test_triage.db"


def _reset_db() -> None:
    from pathlib import Path

    if Path(TEST_DB).exists():
        Path(TEST_DB).unlink()


def test_login_required(monkeypatch):
    _reset_db()
    monkeypatch.setenv("DATABASE_PATH", str(TEST_DB))

    from app.main import app
    from app.db import init_db

    init_db()
    client = TestClient(app)
    resp = client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"


def test_create_ticket_launches_run(monkeypatch):
    _reset_db()
    monkeypatch.setenv("DATABASE_PATH", str(TEST_DB))

    from app.main import app
    from app.db import get_incident_run, init_db, list_tickets

    init_db()
    client = TestClient(app)
    login = client.post("/login", data={"email": "demo@signaldesk.ai", "password": "demo123"}, follow_redirects=False)
    assert login.status_code == 303

    create = client.post(
        "/tickets",
        data={
            "customer_name": "Test User",
            "account_id": "ACC-1",
            "area": "Parramatta",
            "service_type": "Mobile Data",
            "priority": "P2",
            "description": "Service is unstable across multiple devices in the area.",
            "latitude": "-33.8150",
            "longitude": "151.0011",
        },
        follow_redirects=False,
    )
    assert create.status_code == 303
    rows = list_tickets()
    assert len(rows) == 1
    assert rows[0]["incident_run_id"] is not None
    run = get_incident_run(int(rows[0]["incident_run_id"]))
    assert run is not None


def test_run_api_returns_trace(monkeypatch):
    _reset_db()
    monkeypatch.setenv("DATABASE_PATH", str(TEST_DB))

    from app.db import (
        create_incident_run,
        create_ticket,
        init_db,
        save_artifact,
        save_escalation,
        save_notification,
        upsert_step,
        update_incident_run,
    )
    from app.main import app

    init_db()
    ticket_id = create_ticket(
        1,
        {
            "customer_name": "Trace User",
            "account_id": "ACC-2",
            "area": "Sydney CBD",
            "service_type": "Business Internet",
            "priority": "P1",
            "description": "Internet degradation in the building for multiple tenants.",
            "latitude": -33.8688,
            "longitude": 151.2093,
        },
    )
    run_id = create_incident_run(ticket_id, True)
    upsert_step(run_id, "network", "Network assessment agent", "completed", "Mock detail", {"latency_ms": 123})
    save_artifact(
        run_id,
        {
            "artifact_type": "noc_escalation",
            "title": "Escalation",
            "content": "Body",
            "rationale": "Why",
        },
    )
    save_escalation(
        run_id,
        {
            "team": "network-operations",
            "external_id": "NOC-00001",
            "severity": "P1",
            "status": "open",
            "summary": "Escalated to NOC",
            "payload": {"cells": ["CBD-FBR-01"]},
        },
    )
    save_notification(
        run_id,
        {
            "channel": "email",
            "recipient": "noc@signaldesk.ai",
            "status": "drafted",
            "subject": "NOC escalation",
            "body": "Body",
        },
    )
    update_incident_run(run_id, status="completed", executive_summary="Done")

    client = TestClient(app)
    client.post("/login", data={"email": "demo@signaldesk.ai", "password": "demo123"})
    resp = client.get(f"/api/runs/{run_id}")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["run"]["status"] == "completed"
    assert payload["steps"][0]["step_key"] == "network"
    assert payload["artifacts"][0]["title"] == "Escalation"
    assert payload["escalations"][0]["external_id"] == "NOC-00001"
    assert payload["notifications"][0]["recipient"] == "noc@signaldesk.ai"


def test_demo_workflow_persists_multiple_artifacts_and_actions(monkeypatch):
    _reset_db()
    monkeypatch.setenv("DATABASE_PATH", str(TEST_DB))

    from app.agents import run_incident_workflow
    from app.db import (
        create_incident_run,
        create_ticket,
        get_incident_run,
        init_db,
        list_artifacts,
        list_escalations,
        list_notifications,
        list_steps,
    )

    init_db()
    ticket_id = create_ticket(
        1,
        {
            "customer_name": "Ava N.",
            "account_id": "ACC-20491",
            "area": "Parramatta",
            "service_type": "Mobile Data",
            "priority": "P1",
            "description": "Customer reports intermittent mobile data outage and unstable signal since 09:10 across the Parramatta CBD area.",
            "latitude": -33.8150,
            "longitude": 151.0011,
        },
    )
    run_id = create_incident_run(ticket_id, True)
    result = asyncio.run(run_incident_workflow(ticket_id, run_id))

    run = get_incident_run(run_id)
    assert run is not None
    assert run["status"] == "completed"
    assert result.disposition == "matched_existing_incident"
    assert len(list_steps(run_id)) >= 8
    assert len(list_artifacts(run_id)) == 2
    assert len(list_escalations(run_id)) == 1
    assert len(list_notifications(run_id)) == 1


def test_telecom_tool_layer_returns_history_and_change_context():
    from app.telecom_tools import (
        classify_change_risk,
        get_change_windows,
        get_network_history,
        get_network_snapshot,
        search_active_issues,
    )

    issues = search_active_issues("Parramatta", "Mobile Data")
    snapshot = get_network_snapshot("Parramatta")
    history = get_network_history("Parramatta")
    changes = get_change_windows("Parramatta", "Mobile Data")
    risk = classify_change_risk(changes, degraded=True)

    assert issues[0]["issue_id"] == "INC-24091"
    assert snapshot["latency_ms"] >= 200
    assert len(history) >= 4
    assert changes[0]["change_id"] == "CHG-8831"
    assert risk["change_related"] is True
