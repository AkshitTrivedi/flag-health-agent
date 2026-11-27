"""Pydantic models for Flagsmith experiment configuration, check findings, and approvals."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Severity(StrEnum):
    BLOCKER = "BLOCKER"
    WARNING = "WARNING"
    OK = "OK"
    INFO = "INFO"


class ProposedAction(BaseModel):
    """A concrete, human-approved remediation proposed by deterministic rules."""

    action_id: str
    action_type: str
    label: str
    description: str
    target: str
    payload: dict[str, Any] = Field(default_factory=dict)
    requires_human_approval: bool = True


class Finding(BaseModel):
    """Single deterministic check result citing Flagsmith docs and exact evidence."""

    check_id: str
    title: str
    severity: Severity
    message: str
    doc_url: str
    evidence_refs: list[str] = Field(default_factory=list)
    proposed_action: ProposedAction | None = None


class MetricConfig(BaseModel):
    """Flagsmith experiment metric definition."""

    id: int | None = None
    name: str
    event_name: str
    aggregation: str = "occurrence"
    direction: str = "increase"


class MultivariateOption(BaseModel):
    """Multivariate variation option configured on a Flagsmith feature."""

    id: int | None = None
    value: str
    default_percentage_allocation: float = 0.0
    key: str | None = None


class ExperimentConfig(BaseModel):
    """Flagsmith experiment setup read from Flagsmith API/MCP or exported JSON."""

    id: int | None = None
    name: str
    feature_name: str
    hypothesis: str = ""
    status: str = "draft"
    metrics: list[MetricConfig] = Field(default_factory=list)
    multivariate_options: list[MultivariateOption] = Field(default_factory=list)


class PreLaunchReport(BaseModel):
    """Structured pre-launch audit verdict computed strictly by Python rules."""

    experiment_name: str
    feature_name: str
    ready_to_launch: bool
    blocker_count: int
    warning_count: int
    ok_count: int
    findings: list[Finding]
    auto_started: bool = False
    evidence: dict[str, Any] = Field(default_factory=dict)
