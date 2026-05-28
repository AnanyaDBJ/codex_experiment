from __future__ import annotations

ACTIVE_ISSUES = [
    {
        "issue_id": "INC-24091",
        "title": "West Sydney mobile packet loss spike",
        "area": "Parramatta",
        "service_type": "Mobile Data",
        "status": "investigating",
        "summary": "Elevated packet loss across three LTE sectors after a transport flap.",
        "response_hint": "We are already working on a known mobile data issue in Parramatta.",
    },
    {
        "issue_id": "INC-24102",
        "title": "CBD enterprise fiber latency regression",
        "area": "Sydney CBD",
        "service_type": "Business Internet",
        "status": "mitigating",
        "summary": "Latency above threshold on the market street aggregation ring.",
        "response_hint": "A known business internet performance issue is active in Sydney CBD.",
    },
]


NETWORK_AREAS = {
    "Parramatta": {
        "latency_ms": 246,
        "packet_loss_pct": 9.8,
        "historical_delta_pct": 61.0,
        "impacted_cells": ["PRM-LTE-03", "PRM-LTE-04", "PRM-5G-02"],
        "history": [
            {"time": "08:00", "latency_ms": 82, "packet_loss_pct": 0.9},
            {"time": "08:30", "latency_ms": 88, "packet_loss_pct": 1.1},
            {"time": "09:00", "latency_ms": 112, "packet_loss_pct": 2.7},
            {"time": "09:30", "latency_ms": 168, "packet_loss_pct": 5.3},
            {"time": "10:00", "latency_ms": 211, "packet_loss_pct": 7.1},
            {"time": "10:30", "latency_ms": 246, "packet_loss_pct": 9.8},
        ],
    },
    "Sydney CBD": {
        "latency_ms": 172,
        "packet_loss_pct": 3.8,
        "historical_delta_pct": 22.0,
        "impacted_cells": ["CBD-FBR-01", "CBD-FBR-02"],
        "history": [
            {"time": "08:00", "latency_ms": 88, "packet_loss_pct": 0.6},
            {"time": "08:30", "latency_ms": 92, "packet_loss_pct": 0.8},
            {"time": "09:00", "latency_ms": 101, "packet_loss_pct": 1.2},
            {"time": "09:30", "latency_ms": 127, "packet_loss_pct": 2.1},
            {"time": "10:00", "latency_ms": 152, "packet_loss_pct": 3.0},
            {"time": "10:30", "latency_ms": 172, "packet_loss_pct": 3.8},
        ],
    },
    "Chatswood": {
        "latency_ms": 71,
        "packet_loss_pct": 0.8,
        "historical_delta_pct": 4.0,
        "impacted_cells": ["CHW-5G-07"],
        "history": [
            {"time": "08:00", "latency_ms": 62, "packet_loss_pct": 0.4},
            {"time": "08:30", "latency_ms": 66, "packet_loss_pct": 0.5},
            {"time": "09:00", "latency_ms": 65, "packet_loss_pct": 0.5},
            {"time": "09:30", "latency_ms": 69, "packet_loss_pct": 0.7},
            {"time": "10:00", "latency_ms": 71, "packet_loss_pct": 0.8},
            {"time": "10:30", "latency_ms": 68, "packet_loss_pct": 0.6},
        ],
    },
    "Newcastle": {
        "latency_ms": 188,
        "packet_loss_pct": 4.9,
        "historical_delta_pct": 37.0,
        "impacted_cells": ["NEW-FBR-03", "NEW-5G-05"],
        "history": [
            {"time": "08:00", "latency_ms": 84, "packet_loss_pct": 0.8},
            {"time": "08:30", "latency_ms": 89, "packet_loss_pct": 0.9},
            {"time": "09:00", "latency_ms": 108, "packet_loss_pct": 1.4},
            {"time": "09:30", "latency_ms": 134, "packet_loss_pct": 2.4},
            {"time": "10:00", "latency_ms": 166, "packet_loss_pct": 3.7},
            {"time": "10:30", "latency_ms": 188, "packet_loss_pct": 4.9},
        ],
    },
}

CHANGE_WINDOWS = [
    {
        "change_id": "CHG-8831",
        "area": "Parramatta",
        "service_type": "Mobile Data",
        "status": "in_progress",
        "window": "09:00-11:00",
        "summary": "Transport failover validation on the West Sydney aggregation path.",
    },
    {
        "change_id": "CHG-8837",
        "area": "Sydney CBD",
        "service_type": "Business Internet",
        "status": "planned",
        "window": "22:00-23:00",
        "summary": "After-hours maintenance on CBD enterprise fiber ring.",
    },
    {
        "change_id": "CHG-8844",
        "area": "Newcastle",
        "service_type": "Home Broadband",
        "status": "in_progress",
        "window": "09:30-11:30",
        "summary": "Core edge maintenance on the Newcastle residential backhaul cluster.",
    },
]


def lookup_active_issues(area: str, service_type: str) -> list[dict]:
    area_norm = area.strip().lower()
    service_norm = service_type.strip().lower()
    return [
        issue
        for issue in ACTIVE_ISSUES
        if issue["area"].lower() == area_norm or issue["service_type"].lower() == service_norm
    ]


def lookup_network_area(area: str) -> dict:
    return NETWORK_AREAS.get(
        area,
        {
            "latency_ms": 94,
            "packet_loss_pct": 1.1,
            "historical_delta_pct": 6.5,
            "impacted_cells": [f"{area[:3].upper() or 'UNK'}-EDGE-01"],
            "history": [
                {"time": "08:00", "latency_ms": 78, "packet_loss_pct": 0.6},
                {"time": "08:30", "latency_ms": 82, "packet_loss_pct": 0.7},
                {"time": "09:00", "latency_ms": 84, "packet_loss_pct": 0.8},
                {"time": "09:30", "latency_ms": 89, "packet_loss_pct": 0.9},
                {"time": "10:00", "latency_ms": 94, "packet_loss_pct": 1.1},
                {"time": "10:30", "latency_ms": 92, "packet_loss_pct": 0.9},
            ],
        },
    )


def lookup_change_windows(area: str, service_type: str) -> list[dict]:
    area_norm = area.strip().lower()
    service_norm = service_type.strip().lower()
    return [
        change
        for change in CHANGE_WINDOWS
        if change["area"].lower() == area_norm or change["service_type"].lower() == service_norm
    ]
