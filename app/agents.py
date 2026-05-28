from __future__ import annotations

import asyncio
from dataclasses import dataclass
from textwrap import dedent
from typing import Any

from pydantic import BaseModel

from app.config import settings
from app.db import (
    get_ticket,
    save_escalation,
    save_artifact,
    save_notification,
    update_incident_run,
    upsert_step,
)
from app.models import CodexArtifact, CorrelationResult, NetworkAssessmentResult, WorkflowResult
from app.telecom_tools import (
    classify_change_risk,
    get_change_windows as telecom_get_change_windows,
    get_network_history as telecom_get_network_history,
    get_network_snapshot as telecom_get_network_snapshot,
    search_active_issues as telecom_search_active_issues,
)

try:
    from agents import Agent, Runner, function_tool
except Exception:  # pragma: no cover - local fallback for environments without the SDK
    Agent = None
    Runner = None

    def function_tool(func):  # type: ignore
        return func


class CorrelationOutput(BaseModel):
    matched: bool
    issue_id: str | None = None
    issue_title: str | None = None
    confidence: float
    summary: str
    response_hint: str


class NetworkOutput(BaseModel):
    degraded: bool
    confidence: float
    latency_ms: int
    packet_loss_pct: float
    impacted_cells: list[str]
    historical_delta_pct: float
    summary: str


class ArtifactOutput(BaseModel):
    artifact_type: str
    title: str
    content: str
    rationale: str


class ChangeOutput(BaseModel):
    change_related: bool
    confidence: float
    summary: str
    overlapping_changes: list[str]


@dataclass
class WorkflowContext:
    ticket: dict[str, Any]


@function_tool
def search_active_issues(area: str, service_type: str) -> list[dict[str, Any]]:
    return telecom_search_active_issues(area, service_type)


@function_tool
def assess_network_area(area: str) -> dict[str, Any]:
    return telecom_get_network_snapshot(area)


@function_tool
def fetch_area_history(area: str) -> list[dict[str, Any]]:
    return telecom_get_network_history(area)


@function_tool
def lookup_change_calendar(area: str, service_type: str) -> list[dict[str, Any]]:
    return telecom_get_change_windows(area, service_type)


def build_agents() -> tuple[Any, Any, Any, Any]:
    if Agent is None:
        return None, None, None, None

    correlation_agent = Agent[WorkflowContext](
        name="Issue Correlation Agent",
        model=settings.reasoning_model,
        instructions=dedent(
            """
            You triage telecom incidents by checking whether an incoming ticket overlaps
            with an active known issue. Use the search_active_issues tool. Return a concise,
            structured assessment with confidence.
            """
        ).strip(),
        tools=[search_active_issues],
        output_type=CorrelationOutput,
    )

    network_agent = Agent[WorkflowContext](
        name="Network Assessment Agent",
        model=settings.reasoning_model,
        instructions=dedent(
            """
            You assess network health in the impacted ticket area. Use the assess_network_area
            tool and decide whether there is likely area-level degradation versus a customer-only issue.
            """
        ).strip(),
        tools=[assess_network_area, fetch_area_history],
        output_type=NetworkOutput,
    )

    change_agent = Agent[WorkflowContext](
        name="Change Correlation Agent",
        model=settings.reasoning_model,
        instructions=dedent(
            """
            You check whether a live telecom incident overlaps with planned or in-progress change windows.
            Use the lookup_change_calendar tool and produce a structured assessment of change-related risk.
            """
        ).strip(),
        tools=[lookup_change_calendar],
        output_type=ChangeOutput,
    )

    codex_agent = Agent[WorkflowContext](
        name="Codex Operations Agent",
        model=settings.codex_model,
        instructions=dedent(
            """
            You are an operations-focused Codex agent. Produce durable artifacts, not chatter.
            If the incident matches a known outage, generate a customer update.
            If the incident looks new, generate a network escalation note with diagnostic checklist.
            You may also produce status-page or support playbook style content when asked.
            """
        ).strip(),
        output_type=ArtifactOutput,
    )
    return correlation_agent, network_agent, change_agent, codex_agent


async def _demo_correlation(ticket: dict[str, Any]) -> CorrelationResult:
    await asyncio.sleep(1.2)
    matches = telecom_search_active_issues(ticket["area"], ticket["service_type"])
    if matches:
        issue = matches[0]
        return CorrelationResult(
            matched=True,
            issue_id=issue["issue_id"],
            issue_title=issue["title"],
            confidence=0.93,
            summary=issue["summary"],
            response_hint=issue["response_hint"],
        )
    return CorrelationResult(
        matched=False,
        confidence=0.41,
        summary="No active issue matched the area and service pair strongly enough.",
        response_hint="No known issue matched this customer request.",
    )


async def _demo_network(ticket: dict[str, Any]) -> NetworkAssessmentResult:
    await asyncio.sleep(1.6)
    metrics = telecom_get_network_snapshot(ticket["area"])
    degraded = metrics["packet_loss_pct"] >= 2.5 or metrics["latency_ms"] >= 150
    summary = (
        f"Packet loss is {metrics['packet_loss_pct']}% and latency is {metrics['latency_ms']} ms, "
        f"{metrics['historical_delta_pct']}% above the area baseline."
        if degraded
        else "Network indicators are within expected range for this area."
    )
    return NetworkAssessmentResult(
        degraded=degraded,
        confidence=0.88 if degraded else 0.53,
        latency_ms=metrics["latency_ms"],
        packet_loss_pct=metrics["packet_loss_pct"],
        impacted_cells=metrics["impacted_cells"],
        historical_delta_pct=metrics["historical_delta_pct"],
        summary=summary,
    )


async def _demo_history(area: str) -> dict[str, Any]:
    await asyncio.sleep(0.5)
    history = telecom_get_network_history(area)
    worst_packet_loss = max(point["packet_loss_pct"] for point in history)
    return {
        "history": history,
        "summary": f"Telemetry trend shows packet loss peaking at {worst_packet_loss}% over the last two hours.",
    }


async def _demo_change_analysis(ticket: dict[str, Any], network: NetworkAssessmentResult) -> dict[str, Any]:
    await asyncio.sleep(0.7)
    changes = telecom_get_change_windows(ticket["area"], ticket["service_type"])
    assessment = classify_change_risk(changes, network.degraded)
    return {
        **assessment,
        "overlapping_changes": [change["change_id"] for change in changes],
        "changes": changes,
    }


async def _demo_customer_impact(
    ticket: dict[str, Any], correlation: CorrelationResult, network: NetworkAssessmentResult
) -> dict[str, Any]:
    await asyncio.sleep(0.8)
    exposed_customers = 1280 if correlation.matched else (480 if network.degraded else 24)
    return {
        "affected_customers_estimate": exposed_customers,
        "sla_risk": "high" if ticket["priority"] == "P1" or network.degraded else "medium",
        "channels": ["support", "noc", "customer_comms"] if network.degraded else ["support"],
        "summary": f"Estimated {exposed_customers} customers are exposed in {ticket['area']}.",
    }


async def _demo_artifact(
    ticket: dict[str, Any],
    correlation: CorrelationResult,
    network: NetworkAssessmentResult,
    change_analysis: dict[str, Any],
    disposition: str,
) -> CodexArtifact:
    await asyncio.sleep(1.0)
    if correlation.matched and correlation.issue_id:
        return CodexArtifact(
            artifact_type="customer_update",
            title=f"Customer update for {correlation.issue_id}",
            content=dedent(
                f"""
                Hi {ticket['customer_name']},

                We have linked your report to our active incident {correlation.issue_id}
                affecting {ticket['area']} {ticket['service_type'].lower()} services.
                Our network team is already engaged and current observations show
                latency around {network.latency_ms} ms with packet loss at {network.packet_loss_pct}%.
                {change_analysis['summary']}

                Next update: within 30 minutes, or sooner if service stabilizes.
                """
            ).strip(),
            rationale="Codex generated a customer-safe update grounded in the correlated incident and live network evidence.",
        )
    if disposition == "needs_support_followup":
        return CodexArtifact(
            artifact_type="support_playbook",
            title=f"Support troubleshooting plan for {ticket['area']}",
            content=dedent(
                f"""
                Support assessment:
                - No active outage correlation was found for {ticket['area']} {ticket['service_type'].lower()} service.
                - Area telemetry is within expected range with latency at {network.latency_ms} ms and packet loss at {network.packet_loss_pct}%.
                - No strong overlapping network change appears causal.

                Recommended next actions:
                1. Validate modem / handset symptoms and local network environment.
                2. Check account provisioning and recent plan or device changes.
                3. Collect device diagnostics before escalating to engineering.
                """
            ).strip(),
            rationale="Codex generated a support-first troubleshooting artifact because the evidence does not support an area outage.",
        )
    return CodexArtifact(
        artifact_type="noc_escalation",
        title=f"NOC escalation draft for {ticket['area']}",
        content=dedent(
            f"""
            Incident hypothesis:
            Area-level degradation suspected in {ticket['area']} for {ticket['service_type']}.

            Evidence:
            - Latency: {network.latency_ms} ms
            - Packet loss: {network.packet_loss_pct}%
            - Historical delta: {network.historical_delta_pct}%
            - Impacted cells: {", ".join(network.impacted_cells)}
            - Change correlation: {change_analysis['summary']}

            Requested actions:
            1. Validate transport path health for impacted cells.
            2. Compare backhaul errors against the 7-day baseline.
            3. Confirm whether a planned change window overlaps the degradation start time.
            4. Update support with blast-radius estimate within 15 minutes.
            """
        ).strip(),
        rationale="Codex generated an operational artifact for the networking team with evidence and next actions.",
    )


async def _demo_secondary_artifact(
    ticket: dict[str, Any],
    disposition: str,
    correlation: CorrelationResult,
    network: NetworkAssessmentResult,
) -> CodexArtifact:
    await asyncio.sleep(0.6)
    if disposition == "new_network_issue_suspected":
        return CodexArtifact(
            artifact_type="status_page_draft",
            title=f"Stakeholder status draft for {ticket['area']}",
            content=dedent(
                f"""
                We are investigating a service degradation affecting {ticket['service_type'].lower()} customers in {ticket['area']}.
                Current signals indicate elevated latency ({network.latency_ms} ms) and packet loss ({network.packet_loss_pct}%).
                Engineering is assessing the impacted cells and transport path before issuing the next public update.
                """
            ).strip(),
            rationale="Codex generated a concise status-style communication for stakeholders and support leads.",
        )
    if disposition == "matched_existing_incident":
        return CodexArtifact(
            artifact_type="support_playbook",
            title=f"Support playbook note for {correlation.issue_id or 'active issue'}",
            content=dedent(
                f"""
                Support handling notes:
                1. Link incoming contacts in {ticket['area']} to {correlation.issue_id or 'the active issue'}.
                2. Reassure the customer that engineering already owns mitigation.
                3. Offer the next update window within 30 minutes.
                4. Escalate only if voice or emergency-service impact is reported.
                """
            ).strip(),
            rationale="Codex generated an internal support playbook to standardize first-line handling.",
        )
    return CodexArtifact(
        artifact_type="customer_update",
        title=f"Customer follow-up draft for {ticket['customer_name']}",
        content=dedent(
            f"""
            Hi {ticket['customer_name']},

            We have reviewed your report for {ticket['service_type'].lower()} service in {ticket['area']}.
            At this stage we do not see evidence of a wider area outage, so our support team will continue with account and device-level troubleshooting.

            We will contact you with the next diagnostic step shortly.
            """
        ).strip(),
        rationale="Codex generated a customer-facing follow-up for the support-led path.",
    )


def _build_actions(
    run_id: int,
    ticket: dict[str, Any],
    disposition: str,
    artifact: CodexArtifact,
    network: NetworkAssessmentResult,
    customer_impact: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    if disposition == "new_network_issue_suspected":
        return {
            "escalations": [
                {
                    "team": "network-operations",
                    "external_id": f"NOC-{run_id:05d}",
                    "severity": ticket["priority"],
                    "status": "open",
                    "summary": f"Area degradation suspected in {ticket['area']} for {ticket['service_type']}.",
                    "payload": {
                        "cells": network.impacted_cells,
                        "packet_loss_pct": network.packet_loss_pct,
                        "latency_ms": network.latency_ms,
                    },
                },
                {
                    "team": "support-desk",
                    "external_id": f"SUP-{run_id:05d}",
                    "severity": ticket["priority"],
                    "status": "pending_customer_update",
                    "summary": "Support case created to coordinate customer comms and engineering ownership.",
                    "payload": {
                        "customer_name": ticket["customer_name"],
                        "account_id": ticket["account_id"],
                    },
                },
            ],
            "notifications": [
                {
                    "channel": "email",
                    "recipient": "noc@signaldesk.ai",
                    "status": "drafted",
                    "subject": f"[{ticket['priority']}] {ticket['area']} {ticket['service_type']} degradation suspected",
                    "body": artifact.content,
                },
                {
                    "channel": "slack",
                    "recipient": "#support-war-room",
                    "status": "queued",
                    "subject": f"Incident {run_id} routed to war room",
                    "body": customer_impact["summary"],
                },
            ],
        }
    return {
        "escalations": [
            {
                "team": "support-desk",
                "external_id": f"SUP-{run_id:05d}",
                "severity": ticket["priority"],
                "status": "response_ready",
                "summary": "Customer response generated and ready for the support agent to send.",
                "payload": {"artifact_type": artifact.artifact_type},
            }
        ],
        "notifications": [
            {
                "channel": "email",
                "recipient": ticket["customer_name"],
                "status": "ready",
                "subject": f"Update on your {ticket['service_type']} issue in {ticket['area']}",
                "body": artifact.content,
            }
        ],
    }


async def _live_correlation(ticket: dict[str, Any]) -> CorrelationResult:
    correlation_agent, _, _, _ = build_agents()
    prompt = (
        f"Ticket area: {ticket['area']}\n"
        f"Service: {ticket['service_type']}\n"
        f"Description: {ticket['description']}\n"
        "Check active issues and decide whether this overlaps with an existing incident."
    )
    result = await Runner.run(correlation_agent, prompt, context=WorkflowContext(ticket=ticket))
    return CorrelationResult(**result.final_output.model_dump())


async def _live_network(ticket: dict[str, Any]) -> NetworkAssessmentResult:
    _, network_agent, _, _ = build_agents()
    prompt = (
        f"Assess area-level network health for {ticket['area']} {ticket['service_type']}.\n"
        f"Customer complaint: {ticket['description']}"
    )
    result = await Runner.run(network_agent, prompt, context=WorkflowContext(ticket=ticket))
    return NetworkAssessmentResult(**result.final_output.model_dump())


async def _live_change(ticket: dict[str, Any]) -> dict[str, Any]:
    _, _, change_agent, _ = build_agents()
    prompt = (
        f"Area: {ticket['area']}\n"
        f"Service: {ticket['service_type']}\n"
        "Check change windows that overlap this incident and determine if a change may be causal."
    )
    result = await Runner.run(change_agent, prompt, context=WorkflowContext(ticket=ticket))
    return result.final_output.model_dump()


async def _live_artifact(
    ticket: dict[str, Any],
    correlation: CorrelationResult,
    network: NetworkAssessmentResult,
    change_analysis: dict[str, Any],
    disposition: str,
) -> CodexArtifact:
    _, _, _, codex_agent = build_agents()
    prompt = dedent(
        f"""
        Ticket details:
        - Customer: {ticket['customer_name']}
        - Area: {ticket['area']}
        - Service: {ticket['service_type']}
        - Description: {ticket['description']}

        Correlation result:
        - matched: {correlation.matched}
        - issue_id: {correlation.issue_id}
        - issue_title: {correlation.issue_title}
        - summary: {correlation.summary}

        Network assessment:
        - degraded: {network.degraded}
        - latency_ms: {network.latency_ms}
        - packet_loss_pct: {network.packet_loss_pct}
        - impacted_cells: {", ".join(network.impacted_cells)}
        - historical_delta_pct: {network.historical_delta_pct}
        Change analysis:
        - change_related: {change_analysis['change_related']}
        - summary: {change_analysis['summary']}
        Expected disposition:
        - {disposition}

        Produce the right operational artifact.
        """
    ).strip()
    result = await Runner.run(codex_agent, prompt, context=WorkflowContext(ticket=ticket))
    return CodexArtifact(**result.final_output.model_dump())


async def run_incident_workflow(ticket_id: int, run_id: int) -> WorkflowResult:
    ticket = get_ticket(ticket_id)
    if not ticket:
        raise ValueError(f"Ticket {ticket_id} not found")

    update_incident_run(run_id, status="in_progress")
    upsert_step(run_id, "ingest", "Ticket ingested", "completed", "Incident run opened and queued for agentic triage.")
    upsert_step(
        run_id,
        "parallel_start",
        "Parallel branches started",
        "completed",
        "Correlation, network, and evidence branches launched concurrently.",
    )
    upsert_step(run_id, "correlation", "Issue correlation agent", "running", "Checking active incidents for overlap.")
    upsert_step(run_id, "network", "Network assessment agent", "running", "Assessing live and historical network health.")
    upsert_step(run_id, "history", "Telemetry history loader", "running", "Loading recent latency and packet-loss trends.")
    upsert_step(run_id, "change", "Change calendar correlation", "running", "Checking overlapping planned and in-progress changes.")
    upsert_step(run_id, "impact", "Customer impact estimator", "running", "Estimating blast radius and communication scope.")

    live_mode = bool(settings.openai_api_key) and not settings.demo_mode and Agent is not None and Runner is not None

    if live_mode:
        correlation, network, history_bundle, change_analysis = await asyncio.gather(
            _live_correlation(ticket),
            _live_network(ticket),
            _demo_history(ticket["area"]),
            _live_change(ticket),
        )
    else:
        correlation, network, history_bundle = await asyncio.gather(
            _demo_correlation(ticket),
            _demo_network(ticket),
            _demo_history(ticket["area"]),
        )
        change_analysis = await _demo_change_analysis(ticket, network)
    customer_impact = await _demo_customer_impact(ticket, correlation, network)

    upsert_step(
        run_id,
        "correlation",
        "Issue correlation agent",
        "completed",
        correlation.summary,
        correlation.model_dump(),
    )
    upsert_step(
        run_id,
        "network",
        "Network assessment agent",
        "completed",
        network.summary,
        network.model_dump(),
    )
    upsert_step(
        run_id,
        "history",
        "Telemetry history loader",
        "completed",
        history_bundle["summary"],
        history_bundle,
    )
    upsert_step(
        run_id,
        "change",
        "Change calendar correlation",
        "completed",
        change_analysis["summary"],
        change_analysis,
    )
    upsert_step(
        run_id,
        "impact",
        "Customer impact estimator",
        "completed",
        customer_impact["summary"],
        customer_impact,
    )

    if correlation.matched and correlation.issue_id:
        disposition = "matched_existing_incident"
        executive_summary = f"Ticket linked to active incident {correlation.issue_id}; customer should receive the current outage update."
        savings_minutes = 42
    elif network.degraded:
        disposition = "new_network_issue_suspected"
        executive_summary = "Area-level degradation detected with no strong active issue match; escalate to networking."
        savings_minutes = 57
    else:
        disposition = "needs_support_followup"
        executive_summary = "No strong outage correlation and network telemetry is stable; route to support troubleshooting."
        savings_minutes = 18

    upsert_step(
        run_id,
        "decision",
        "Disposition selected",
        "completed",
        executive_summary,
        {"disposition": disposition, "savings_minutes": savings_minutes},
    )
    upsert_step(
        run_id,
        "codex",
        "Codex operations agent",
        "running",
        "Generating durable artifacts for customer comms, escalation, and operations.",
    )

    artifact = await (
        _live_artifact(ticket, correlation, network, change_analysis, disposition)
        if live_mode
        else _demo_artifact(ticket, correlation, network, change_analysis, disposition)
    )
    secondary_artifact = await _demo_secondary_artifact(ticket, disposition, correlation, network)
    save_artifact(run_id, artifact.model_dump())
    save_artifact(run_id, secondary_artifact.model_dump())
    upsert_step(
        run_id,
        "codex",
        "Codex operations agent",
        "completed",
        f"{artifact.title} and {secondary_artifact.title}",
        {
            "primary": artifact.model_dump(),
            "secondary": secondary_artifact.model_dump(),
        },
    )
    actions = _build_actions(run_id, ticket, disposition, artifact, network, customer_impact)
    for escalation in actions["escalations"]:
        save_escalation(run_id, escalation)
    for notification in actions["notifications"]:
        save_notification(run_id, notification)
    upsert_step(
        run_id,
        "notify",
        "Operational actions committed",
        "completed",
        f"Persisted {len(actions['escalations'])} escalations and {len(actions['notifications'])} notifications.",
        {
            "escalations": [item["external_id"] for item in actions["escalations"]],
            "notifications": [f"{item['channel']}:{item['recipient']}" for item in actions["notifications"]],
        },
    )

    update_incident_run(
        run_id,
        status="completed",
        disposition=disposition,
        executive_summary=executive_summary,
        savings_minutes=savings_minutes,
    )

    return WorkflowResult(
        disposition=disposition,
        executive_summary=executive_summary,
        correlation=correlation,
        network=network,
        artifact=artifact,
        savings_minutes=savings_minutes,
    )
