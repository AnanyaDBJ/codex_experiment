from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import settings


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dict_factory(cursor: sqlite3.Cursor, row: sqlite3.Row) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(Path(settings.database_path), check_same_thread=False)
    conn.row_factory = _dict_factory
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              email TEXT NOT NULL UNIQUE,
              password TEXT NOT NULL,
              name TEXT NOT NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tickets (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              customer_name TEXT NOT NULL,
              account_id TEXT NOT NULL,
              area TEXT NOT NULL,
              service_type TEXT NOT NULL,
              priority TEXT NOT NULL,
              description TEXT NOT NULL,
              latitude REAL NOT NULL,
              longitude REAL NOT NULL,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS incident_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ticket_id INTEGER NOT NULL,
              status TEXT NOT NULL,
              disposition TEXT,
              executive_summary TEXT,
              savings_minutes INTEGER,
              demo_mode INTEGER NOT NULL DEFAULT 1,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              FOREIGN KEY (ticket_id) REFERENCES tickets(id)
            );

            CREATE TABLE IF NOT EXISTS agent_steps (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              incident_run_id INTEGER NOT NULL,
              step_key TEXT NOT NULL,
              label TEXT NOT NULL,
              status TEXT NOT NULL,
              detail TEXT,
              payload TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              FOREIGN KEY (incident_run_id) REFERENCES incident_runs(id)
            );

            CREATE TABLE IF NOT EXISTS artifacts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              incident_run_id INTEGER NOT NULL,
              artifact_type TEXT NOT NULL,
              title TEXT NOT NULL,
              content TEXT NOT NULL,
              rationale TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (incident_run_id) REFERENCES incident_runs(id)
            );

            CREATE TABLE IF NOT EXISTS escalations (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              incident_run_id INTEGER NOT NULL,
              team TEXT NOT NULL,
              external_id TEXT NOT NULL,
              severity TEXT NOT NULL,
              status TEXT NOT NULL,
              summary TEXT NOT NULL,
              payload TEXT,
              created_at TEXT NOT NULL,
              FOREIGN KEY (incident_run_id) REFERENCES incident_runs(id)
            );

            CREATE TABLE IF NOT EXISTS notifications (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              incident_run_id INTEGER NOT NULL,
              channel TEXT NOT NULL,
              recipient TEXT NOT NULL,
              status TEXT NOT NULL,
              subject TEXT NOT NULL,
              body TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (incident_run_id) REFERENCES incident_runs(id)
            );
            """
        )
        existing = conn.execute("SELECT id FROM users WHERE email = ?", ("demo@signaldesk.ai",)).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO users (email, password, name, created_at) VALUES (?, ?, ?, ?)",
                ("demo@signaldesk.ai", "demo123", "Signal Desk Demo", utcnow()),
            )


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def create_ticket(user_id: int, data: dict[str, Any]) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO tickets (
              user_id, customer_name, account_id, area, service_type, priority,
              description, latitude, longitude, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                data["customer_name"],
                data["account_id"],
                data["area"],
                data["service_type"],
                data["priority"],
                data["description"],
                data["latitude"],
                data["longitude"],
                "received",
                utcnow(),
            ),
        )
        return int(cur.lastrowid)


def list_tickets() -> list[dict[str, Any]]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT tickets.*, incident_runs.id AS incident_run_id, incident_runs.status AS run_status,
                   incident_runs.disposition, incident_runs.executive_summary
            FROM tickets
            LEFT JOIN incident_runs ON incident_runs.ticket_id = tickets.id
            ORDER BY tickets.created_at DESC
            """
        ).fetchall()


def get_ticket(ticket_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        return conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()


def create_incident_run(ticket_id: int, demo_mode: bool) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO incident_runs (ticket_id, status, demo_mode, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticket_id, "queued", int(demo_mode), utcnow(), utcnow()),
        )
        return int(cur.lastrowid)


def update_incident_run(run_id: int, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utcnow()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [run_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE incident_runs SET {assignments} WHERE id = ?", values)


def get_incident_run(run_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        return conn.execute("SELECT * FROM incident_runs WHERE id = ?", (run_id,)).fetchone()


def upsert_step(
    run_id: int,
    step_key: str,
    label: str,
    status: str,
    detail: str,
    payload: dict[str, Any] | None = None,
) -> None:
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM agent_steps WHERE incident_run_id = ? AND step_key = ?",
            (run_id, step_key),
        ).fetchone()
        serialized = json.dumps(payload or {})
        if existing:
            conn.execute(
                """
                UPDATE agent_steps SET label = ?, status = ?, detail = ?, payload = ?, updated_at = ?
                WHERE incident_run_id = ? AND step_key = ?
                """,
                (label, status, detail, serialized, utcnow(), run_id, step_key),
            )
        else:
            conn.execute(
                """
                INSERT INTO agent_steps (
                  incident_run_id, step_key, label, status, detail, payload, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, step_key, label, status, detail, serialized, utcnow(), utcnow()),
            )


def list_steps(run_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        steps = conn.execute(
            "SELECT * FROM agent_steps WHERE incident_run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    for step in steps:
        step["payload"] = json.loads(step["payload"] or "{}")
    return steps


def save_artifact(run_id: int, artifact: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO artifacts (incident_run_id, artifact_type, title, content, rationale, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                artifact["artifact_type"],
                artifact["title"],
                artifact["content"],
                artifact["rationale"],
                utcnow(),
            ),
        )


def list_artifacts(run_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM artifacts WHERE incident_run_id = ? ORDER BY created_at DESC",
            (run_id,),
        ).fetchall()


def save_escalation(run_id: int, escalation: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO escalations (
              incident_run_id, team, external_id, severity, status, summary, payload, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                escalation["team"],
                escalation["external_id"],
                escalation["severity"],
                escalation["status"],
                escalation["summary"],
                json.dumps(escalation.get("payload", {})),
                utcnow(),
            ),
        )


def list_escalations(run_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM escalations WHERE incident_run_id = ? ORDER BY created_at ASC",
            (run_id,),
        ).fetchall()
    for row in rows:
        row["payload"] = json.loads(row["payload"] or "{}")
    return rows


def save_notification(run_id: int, notification: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO notifications (
              incident_run_id, channel, recipient, status, subject, body, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                notification["channel"],
                notification["recipient"],
                notification["status"],
                notification["subject"],
                notification["body"],
                utcnow(),
            ),
        )


def list_notifications(run_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM notifications WHERE incident_run_id = ? ORDER BY created_at ASC",
            (run_id,),
        ).fetchall()


def get_dashboard_metrics() -> dict[str, Any]:
    with get_conn() as conn:
        total_tickets = conn.execute("SELECT COUNT(*) AS count FROM tickets").fetchone()["count"]
        open_runs = conn.execute(
            "SELECT COUNT(*) AS count FROM incident_runs WHERE status IN ('queued', 'in_progress')"
        ).fetchone()["count"]
        total_saved = conn.execute(
            "SELECT COALESCE(SUM(savings_minutes), 0) AS total FROM incident_runs"
        ).fetchone()["total"]
        matched_existing = conn.execute(
            "SELECT COUNT(*) AS count FROM incident_runs WHERE disposition = 'matched_existing_incident'"
        ).fetchone()["count"]
        suspected_new = conn.execute(
            "SELECT COUNT(*) AS count FROM incident_runs WHERE disposition = 'new_network_issue_suspected'"
        ).fetchone()["count"]
    return {
        "total_tickets": total_tickets,
        "open_runs": open_runs,
        "total_saved": total_saved,
        "matched_existing": matched_existing,
        "suspected_new": suspected_new,
    }
