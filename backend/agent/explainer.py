"""Grounded LLM Explainer & Chat Triage with deterministic claim verification."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from agent.llm import LLMRouter, ToolSpec
from agent.verifier import verify_explanation
from checks.models import PreLaunchReport, Severity
from checks.results import ResultsReport, ResultsVerdict
from checks.stale import StaleFlagsReport

ToolMode = Literal["prelaunch", "results", "stale"]

AGENT_TOOLS: list[ToolSpec] = [
    ToolSpec(
        name="prelaunch_checker",
        description="Inspect a Flagsmith experiment setup and application source code before launch (checks C1-C8).",
        parameters={
            "type": "object",
            "properties": {
                "experiment_name": {
                    "type": "string",
                    "description": "The Flagsmith experiment or feature name to verify.",
                }
            },
            "required": ["experiment_name"],
        },
    ),
    ToolSpec(
        name="results_reader",
        description="Interpret post-launch experiment Bayesian results, win probability, 95% credible intervals, and SRM checks.",
        parameters={
            "type": "object",
            "properties": {
                "experiment_name": {"type": "string"},
            },
            "required": ["experiment_name"],
        },
    ),
    ToolSpec(
        name="stale_flag_finder",
        description="Scan Flagsmith flags and source code to find 100%-rolled-out stale or unreferenced dead flags.",
        parameters={
            "type": "object",
            "properties": {},
        },
    ),
]

_SYSTEM_EXPLAINER = (
    "You are Flag Health Agent ('The model explains. Code decides. A human acts.'). "
    "Summarize ONLY the deterministic findings provided in JSON below in 2-4 crisp sentences for an engineer. "
    "STRICT GROUNDING RULES: "
    "(1) Only cite file:line references present in evidence.files. "
    "(2) Only cite percentages present in evidence.numbers. "
    "(3) NEVER claim to have started, launched, triggered, or activated any experiment — a human must act."
)


class ExplainedResult(BaseModel):
    """LLM or template explanation annotated with deterministic claim verification."""

    explanation: str
    provider: str
    model: str
    fallback_used: bool
    latency_ms: float
    verified: bool
    mismatches: list[str] = Field(default_factory=list)


class AgentToolSelection(BaseModel):
    """Result of routing a natural-language user prompt to one fixed lifecycle tool."""

    tool_name: str
    tool_mode: ToolMode
    tool_args: dict[str, Any] = Field(default_factory=dict)
    provider: str
    model: str
    fallback_used: bool
    latency_ms: float
    errors: list[str] = Field(default_factory=list)


_PCT_EXTRACT_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)%")


def _augment_evidence(base_evidence: dict[str, Any], messages: list[str]) -> dict[str, Any]:
    nums = {str(x) for x in base_evidence.get("numbers", [])}
    for msg in messages:
        for pct in _PCT_EXTRACT_RE.findall(msg):
            nums.add(pct.lstrip("+"))
    return {
        "files": list(base_evidence.get("files", [])),
        "numbers": sorted(nums),
    }


def _template_prelaunch(report: PreLaunchReport) -> str:
    if report.ready_to_launch:
        return (
            f"Pre-launch audit passed for '{report.experiment_name}' ({report.ok_count} OK, "
            "0 blockers). Ready to launch, pending manual start by a human in Flagsmith."
        )
    blockers = [f for f in report.findings if f.severity == Severity.BLOCKER]
    first_refs = [ref for f in blockers for ref in f.evidence_refs][:2]
    ref_note = f" Evidence: {', '.join(first_refs)}." if first_refs else ""
    return (
        f"Blocked before launch for '{report.experiment_name}': "
        f"{report.blocker_count} blocker(s) and {report.warning_count} warning(s) found.{ref_note} "
        "Review each proposed fix and click Approve before starting the experiment manually."
    )


def _template_results(report: ResultsReport) -> str:
    lift_txt = f"{report.lift_pct:+.1f}%" if report.lift_pct is not None else "N/A"
    win_txt = (
        f"{report.chance_to_win_pct:.1f}%"
        if report.chance_to_win_pct is not None
        else "N/A"
    )
    if report.verdict == ResultsVerdict.INVALID_SRM:
        return (
            f"Do NOT ship '{report.experiment_name}': Sample Ratio Mismatch detected "
            f"({report.control_n} vs {report.treatment_n} exposures, p < 0.001). "
            "Fix traffic splitting or SDK exposure consistency before trusting any metrics."
        )
    if report.verdict == ResultsVerdict.SHIP:
        return (
            f"'{report.experiment_name}' meets shipping thresholds ({win_txt} chance to win, "
            f"lift {lift_txt}). A human can review and click Approve to roll out the winner."
        )
    if report.verdict == ResultsVerdict.ROLLBACK:
        return (
            f"Do NOT ship '{report.experiment_name}': treatment is underperforming "
            f"({win_txt} chance to win, lift {lift_txt}). Recommend human-approved rollback."
        )
    ci_txt = (
        f"[{report.ci_low_pct:.1f}%, {report.ci_high_pct:.1f}%]"
        if report.ci_low_pct is not None and report.ci_high_pct is not None
        else "unavailable"
    )
    return (
        f"Do NOT ship '{report.experiment_name}' yet: lift is {lift_txt} with 95% credible "
        f"interval {ci_txt} and {win_txt} chance to win (inconclusive below 95% threshold)."
    )


def _template_stale(report: StaleFlagsReport) -> str:
    flagged = [i.flag_name for i in report.items if i.proposed_action is not None]
    flagged_note = f" Candidates: {', '.join(flagged)}." if flagged else ""
    return (
        f"Audited {report.total_flags} active flag(s): {report.stale_count} stale at 100% rollout, "
        f"{report.dead_count} unreferenced in code, and {report.protected_count} protected active "
        f"experiment flag(s).{flagged_note} Click Approve on any flagged item to archive it safely."
    )


async def _explain_with_guard(
    *,
    payload_summary: dict[str, Any],
    fallback_text: str,
    evidence: dict[str, Any],
    router: LLMRouter,
) -> ExplainedResult:
    resp = await router.generate_text(
        messages=[
            {"role": "system", "content": _SYSTEM_EXPLAINER},
            {
                "role": "user",
                "content": json.dumps(payload_summary, indent=2),
            },
        ],
        fallback_text=fallback_text,
    )

    if resp.provider == "deterministic-fallback":
        return ExplainedResult(
            explanation=fallback_text,
            provider=resp.provider,
            model=resp.model,
            fallback_used=True,
            latency_ms=resp.latency_ms,
            verified=True,
            mismatches=[],
        )

    check = verify_explanation(resp.text, evidence)
    if check.passed:
        return ExplainedResult(
            explanation=resp.text,
            provider=resp.provider,
            model=resp.model,
            fallback_used=resp.fallback_used,
            latency_ms=resp.latency_ms,
            verified=True,
            mismatches=[],
        )

    return ExplainedResult(
        explanation=fallback_text,
        provider=f"deterministic-fallback (blocked {resp.provider})",
        model="verified-template-v1",
        fallback_used=True,
        latency_ms=resp.latency_ms,
        verified=False,
        mismatches=check.mismatches,
    )


async def explain_prelaunch(report: PreLaunchReport, router: LLMRouter) -> ExplainedResult:
    """Explain C1-C8 findings using configured LLMs guarded by verify_explanation()."""
    evidence = _augment_evidence(report.evidence, [f.message for f in report.findings])
    payload = {
        "experiment_name": report.experiment_name,
        "ready_to_launch": report.ready_to_launch,
        "blocker_count": report.blocker_count,
        "warning_count": report.warning_count,
        "evidence": evidence,
        "findings": [
            {
                "id": f.check_id,
                "severity": str(f.severity),
                "message": f.message,
                "refs": f.evidence_refs,
            }
            for f in report.findings
        ],
    }
    return await _explain_with_guard(
        payload_summary=payload,
        fallback_text=_template_prelaunch(report),
        evidence=evidence,
        router=router,
    )


async def explain_results(report: ResultsReport, router: LLMRouter) -> ExplainedResult:
    """Explain Bayesian R1-R5 results using configured LLMs guarded by verify_explanation()."""
    evidence = _augment_evidence(report.evidence, [f.message for f in report.findings])
    payload = {
        "experiment_name": report.experiment_name,
        "metric_name": report.metric_name,
        "verdict": str(report.verdict),
        "safe_to_ship": report.safe_to_ship,
        "lift_pct": report.lift_pct,
        "ci_low_pct": report.ci_low_pct,
        "ci_high_pct": report.ci_high_pct,
        "chance_to_win_pct": report.chance_to_win_pct,
        "srm_p_value": report.srm_p_value,
        "days_running": report.days_running,
        "evidence": evidence,
        "findings": [
            {"id": f.check_id, "severity": str(f.severity), "message": f.message}
            for f in report.findings
        ],
    }
    return await _explain_with_guard(
        payload_summary=payload,
        fallback_text=_template_results(report),
        evidence=evidence,
        router=router,
    )


async def explain_stale(report: StaleFlagsReport, router: LLMRouter) -> ExplainedResult:
    """Explain stale/dead flag audit using configured LLMs guarded by verify_explanation()."""
    evidence = _augment_evidence(report.evidence, [item.reason for item in report.items])
    payload = {
        "total_flags": report.total_flags,
        "stale_count": report.stale_count,
        "dead_count": report.dead_count,
        "protected_count": report.protected_count,
        "evidence": evidence,
        "items": [
            {
                "flag": item.flag_name,
                "status": item.status,
                "rollout_pct": item.rollout_percentage,
                "age_days": item.age_days,
                "code_refs": item.code_refs,
            }
            for item in report.items
        ],
    }
    return await _explain_with_guard(
        payload_summary=payload,
        fallback_text=_template_stale(report),
        evidence=evidence,
        router=router,
    )


def _map_tool_mode(tool_name: str | None) -> ToolMode:
    if tool_name == "results_reader":
        return "results"
    if tool_name == "stale_flag_finder":
        return "stale"
    return "prelaunch"


async def answer_with_agent(
    user_message: str,
    router: LLMRouter,
) -> AgentToolSelection:
    """Select one lifecycle tool for a user query via LLM router with rule fallback."""
    routed = await router.route(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Flag Health Agent. Route the user's request to exactly one tool: "
                    "prelaunch_checker (pre-launch checks, missing events, exposures, hypothesis), "
                    "results_reader (win probability, lift, credible intervals, SRM, ship decisions), "
                    "or stale_flag_finder (100% rolled-out stale or unreferenced dead flags)."
                ),
            },
            {"role": "user", "content": user_message},
        ],
        tools=AGENT_TOOLS,
    )
    tool_name = routed.tool_name or "prelaunch_checker"
    return AgentToolSelection(
        tool_name=tool_name,
        tool_mode=_map_tool_mode(tool_name),
        tool_args=routed.tool_args,
        provider=routed.provider,
        model=routed.model,
        fallback_used=routed.fallback_used,
        latency_ms=routed.latency_ms,
        errors=routed.errors,
    )
