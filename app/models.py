from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


Disposition = Literal[
    "matched_existing_incident",
    "new_network_issue_suspected",
    "needs_support_followup",
]


class TicketCreate(BaseModel):
    customer_name: str = Field(min_length=2)
    account_id: str = Field(min_length=3)
    area: str = Field(min_length=2)
    service_type: str = Field(min_length=2)
    priority: str = Field(default="P2")
    description: str = Field(min_length=10)
    latitude: float
    longitude: float


class CorrelationResult(BaseModel):
    matched: bool
    issue_id: str | None = None
    issue_title: str | None = None
    confidence: float
    summary: str
    response_hint: str


class NetworkAssessmentResult(BaseModel):
    degraded: bool
    confidence: float
    latency_ms: int
    packet_loss_pct: float
    impacted_cells: list[str]
    historical_delta_pct: float
    summary: str


class CodexArtifact(BaseModel):
    artifact_type: Literal["customer_update", "noc_escalation", "support_playbook", "status_page_draft"]
    title: str
    content: str
    rationale: str


class WorkflowResult(BaseModel):
    disposition: Disposition
    executive_summary: str
    correlation: CorrelationResult
    network: NetworkAssessmentResult
    artifact: CodexArtifact
    savings_minutes: int
