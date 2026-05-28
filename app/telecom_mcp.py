from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.telecom_tools import (
    classify_change_risk,
    get_change_windows,
    get_network_history,
    get_network_snapshot,
    search_active_issues,
)


mcp = FastMCP(
    name="SignalDesk Telecom MCP",
    instructions=(
        "Telecom incident triage tools for active issue correlation, network health, telemetry history, "
        "and change-window assessment."
    ),
)


@mcp.tool(description="Find active telecom incidents that overlap an area and service type.")
def search_active_incidents(area: str, service_type: str) -> list[dict]:
    return search_active_issues(area, service_type)


@mcp.tool(description="Get the latest latency, packet loss, and impacted cell snapshot for an area.")
def get_area_network_snapshot(area: str) -> dict:
    return get_network_snapshot(area)


@mcp.tool(description="Get recent network telemetry history for an area.")
def get_area_network_history(area: str) -> list[dict]:
    return get_network_history(area)


@mcp.tool(description="Find planned or in-progress change windows that overlap an area and service type.")
def get_area_change_windows(area: str, service_type: str) -> list[dict]:
    return get_change_windows(area, service_type)


@mcp.tool(description="Assess whether current degradation is likely related to overlapping change windows.")
def assess_change_risk(area: str, service_type: str, degraded: bool) -> dict:
    changes = get_change_windows(area, service_type)
    return {
        **classify_change_risk(changes, degraded),
        "overlapping_changes": [change["change_id"] for change in changes],
    }


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
