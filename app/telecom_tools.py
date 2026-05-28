from __future__ import annotations

from typing import Any

from app.demo_data import lookup_active_issues, lookup_change_windows, lookup_network_area


def search_active_issues(area: str, service_type: str) -> list[dict[str, Any]]:
    return lookup_active_issues(area, service_type)


def get_network_snapshot(area: str) -> dict[str, Any]:
    metrics = lookup_network_area(area)
    return {
        "latency_ms": metrics["latency_ms"],
        "packet_loss_pct": metrics["packet_loss_pct"],
        "historical_delta_pct": metrics["historical_delta_pct"],
        "impacted_cells": metrics["impacted_cells"],
    }


def get_network_history(area: str) -> list[dict[str, Any]]:
    return lookup_network_area(area)["history"]


def get_change_windows(area: str, service_type: str) -> list[dict[str, Any]]:
    return lookup_change_windows(area, service_type)


def classify_change_risk(changes: list[dict[str, Any]], degraded: bool) -> dict[str, Any]:
    if not changes:
        return {
            "change_related": False,
            "confidence": 0.28,
            "summary": "No overlapping change windows were found for this area and service pair.",
        }
    highest = changes[0]
    return {
        "change_related": degraded and highest["status"] == "in_progress",
        "confidence": 0.76 if degraded and highest["status"] == "in_progress" else 0.49,
        "summary": f"Change {highest['change_id']} overlaps the incident window: {highest['summary']}",
    }
