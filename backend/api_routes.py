"""FastAPI routes connecting Flagsmith client, deterministic checks, LLM explainer, and approvals."""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agent.approvals import ApprovalRecord, ApprovalStore
from agent.explainer import (
    ExplainedResult,
    answer_with_agent,
    explain_prelaunch,
    explain_results,
    explain_stale,
)
from agent.llm import PROVIDER_SPECS, LLMRouter
from checks.models import ExperimentConfig, PreLaunchReport, ProposedAction
from checks.prelaunch import run_prelaunch_checks
from checks.results import ResultsReport, evaluate_from_flagsmith_payload
from checks.stale import FlagRecord, StaleFlagsReport, analyze_stale_flags
from flagsmith_client import FlagsmithAPIError, FlagsmithClient
from scanner.code_scanner import ScanReport, scan_codebase, scan_sources

router = APIRouter(prefix="/svc/api", tags=["flag-health-agent"])

_BACKEND_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BACKEND_DIR.parent
_SNAPSHOT_PATH = _BACKEND_DIR / "fixtures" / "demo_snapshot.json"
_DEMO_SCENES_PATH = _REPO_ROOT / "demo_app" / "fixtures" / "scenes.json"

_APPROVAL_STORE = ApprovalStore()
_ACTION_WORKSPACES: dict[str, Path | None] = {}


class CheckRequest(BaseModel):
    scene_id: str = "broken-signup"
    experiment_name: str | None = None
    use_live_flagsmith: bool = False
    experiment: ExperimentConfig | None = None
    sources: dict[str, str] | None = None


class ResultsRequest(BaseModel):
    scene_id: str = "results-inconclusive"
    experiment_name: str | None = None
    use_live_flagsmith: bool = False


class StaleRequest(BaseModel):
    scene_id: str = "stale-flags"
    use_live_flagsmith: bool = False


class AgentChatRequest(BaseModel):
    message: str
    scene_id: str | None = None


class ApproveRequest(BaseModel):
    dry_run: bool | None = None


class RejectRequest(BaseModel):
    reason: str = ""


class LLMMeta(BaseModel):
    provider: str
    model: str
    fallback_used: bool
    latency_ms: float
    verified: bool
    mismatches: list[str] = Field(default_factory=list)


class CheckResponse(BaseModel):
    scene_id: str
    source_mode: str
    report: PreLaunchReport
    explanation: str
    llm_meta: LLMMeta
    approvals: list[ApprovalRecord]


class ResultsResponse(BaseModel):
    scene_id: str
    source_mode: str
    report: ResultsReport
    explanation: str
    llm_meta: LLMMeta
    approvals: list[ApprovalRecord] = Field(default_factory=list)


class StaleResponse(BaseModel):
    scene_id: str
    source_mode: str
    report: StaleFlagsReport
    explanation: str
    llm_meta: LLMMeta
    approvals: list[ApprovalRecord]


class AgentChatResponse(BaseModel):
    tool_used: str
    tool_mode: str
    scene_id: str
    answer: str
    llm_meta: LLMMeta
    prelaunch_report: PreLaunchReport | None = None
    results_report: ResultsReport | None = None
    stale_report: StaleFlagsReport | None = None
    approvals: list[ApprovalRecord] = Field(default_factory=list)


def _default_dry_run() -> bool:
    if os.getenv("VERCEL", "").strip():
        return True
    raw = os.getenv("APPROVE_DRY_RUN", "true").strip().lower()
    return raw not in {"0", "false", "no"}


def _build_router() -> LLMRouter:
    preferred_name = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    configured = LLMRouter.discover_providers()
    if preferred_name and preferred_name != "auto" and preferred_name in PROVIDER_SPECS:
        model_override = os.getenv("LLM_MODEL", "").strip()
        overrides = {preferred_name: model_override} if model_override else {}
        reordered = [preferred_name] + [
            p.provider for p in configured if p.provider != preferred_name
        ]
        configured = LLMRouter.discover_providers(
            preferred_order=reordered,
            model_overrides=overrides,
        )
    return LLMRouter(providers=configured)


def _build_flagsmith_client() -> FlagsmithClient | None:
    token = os.getenv("FLAGSMITH_API_TOKEN", "").strip()
    if not token:
        return None
    base_url = os.getenv("FLAGSMITH_BASE_URL", "https://api.flagsmith.com/api/v1").strip()
    return FlagsmithClient(api_token=token, base_url=base_url)


@lru_cache(maxsize=1)
def _load_fixture_bundle() -> dict[str, Any]:
    if _DEMO_SCENES_PATH.is_file():
        scenes = json.loads(_DEMO_SCENES_PATH.read_text(encoding="utf-8"))
        snapshot = (
            json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))
            if _SNAPSHOT_PATH.is_file()
            else {}
        )
        return {"scenes": scenes, "source_bundles": snapshot.get("source_bundles", {})}
    if _SNAPSHOT_PATH.is_file():
        return json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    raise RuntimeError("No demo scenes or serverless fixture snapshot found.")


def _scan_scene_code(code_path: str) -> tuple[ScanReport, dict[str, str] | Path]:
    local_dir = _REPO_ROOT / code_path
    if local_dir.is_dir():
        return scan_codebase(local_dir), local_dir

    bundles = _load_fixture_bundle().get("source_bundles", {})
    sources = bundles.get(code_path) or {}
    return scan_sources(sources), sources


def _to_llm_meta(explained: ExplainedResult) -> LLMMeta:
    return LLMMeta(
        provider=explained.provider,
        model=explained.model,
        fallback_used=explained.fallback_used,
        latency_ms=explained.latency_ms,
        verified=explained.verified,
        mismatches=explained.mismatches,
    )


def _register_scene_actions(
    scene_id: str,
    actions: list[ProposedAction],
    workspace_dir: Path | None,
) -> list[ApprovalRecord]:
    records: list[ApprovalRecord] = []
    for action in actions:
        existing = _APPROVAL_STORE.get(action.action_id)
        if existing is not None and existing.status != "pending":
            records.append(existing)
            continue
        created = _APPROVAL_STORE.register_actions(scene_id, [action])
        _ACTION_WORKSPACES[action.action_id] = workspace_dir
        records.extend(created)
    return records


def _lazy_rehydrate_action(action_id: str) -> bool:
    """Rebuild fixture action in-memory if a serverless instance receives approve cold."""
    bundle = _load_fixture_bundle()
    scenes = bundle["scenes"]
    for sid in ("broken-signup", "identity-drift", "clean-ready"):
        scene = scenes.get(sid)
        if not scene:
            continue
        code_path = scene.get("code_path", "")
        scan, target = _scan_scene_code(code_path)
        exp = ExperimentConfig.model_validate(scene["experiment"])
        report = run_prelaunch_checks(exp, scan)
        actions = [f.proposed_action for f in report.findings if f.proposed_action is not None]
        if any(a.action_id == action_id for a in actions):
            ws = target if isinstance(target, Path) else None
            _register_scene_actions(sid, actions, ws)
            return True

    stale_scene = scenes.get("stale-flags")
    if stale_scene:
        code_path = stale_scene.get("code_path", "demo_app")
        _, source_target = _scan_scene_code(code_path)
        flags = [FlagRecord.model_validate(f) for f in stale_scene.get("features", [])]
        stale_report = analyze_stale_flags(flags, source_target)
        actions = [i.proposed_action for i in stale_report.items if i.proposed_action is not None]
        if any(a.action_id == action_id for a in actions):
            ws = source_target if isinstance(source_target, Path) else None
            _register_scene_actions("stale-flags", actions, ws)
            return True
    return False


_SCENE_ALIASES: dict[str, str] = {
    "python-identity-drift": "identity-drift",
    "clean-launch-ready": "clean-ready",
    "inconclusive-pricing": "results-inconclusive",
    "broken-split-srm": "results-srm",
    "stale-inventory": "stale-flags",
}


def _resolve_scene(scenes: dict[str, Any], raw_scene_id: str, fallback_id: str) -> dict[str, Any]:
    canonical = _SCENE_ALIASES.get(raw_scene_id, raw_scene_id)
    return scenes.get(canonical) or scenes[fallback_id]


@router.get("/scenes")
def list_scenes() -> dict[str, Any]:
    bundle = _load_fixture_bundle()
    return {
        "scenes": bundle["scenes"].get("scenes", []),
        "dry_run_default": _default_dry_run(),
    }


async def _run_prelaunch(req: CheckRequest, router_llm: LLMRouter) -> CheckResponse:
    if req.experiment is not None and req.sources is not None:
        resolved_scene_id = req.scene_id or "custom"
        source_mode = "custom"
        exp = req.experiment
        scan = scan_sources(req.sources)
        target: dict[str, str] | Path = req.sources
    else:
        bundle = _load_fixture_bundle()
        scenes = bundle["scenes"]
        scene = _resolve_scene(scenes, req.scene_id, "broken-signup")
        resolved_scene_id = scene["id"]
        source_mode = "fixture"
        exp = ExperimentConfig.model_validate(scene["experiment"])
        code_path = scene.get("code_path", "demo_app/broken_checkout")

        env_key = os.getenv("FLAGSMITH_ENVIRONMENT_KEY", "").strip()
        fs_client = _build_flagsmith_client()
        if req.use_live_flagsmith and fs_client is not None and env_key and req.experiment_name:
            try:
                async with fs_client:
                    exp = await fs_client.load_experiment_config(env_key, req.experiment_name)
                    source_mode = "flagsmith_live"
            except FlagsmithAPIError:
                source_mode = "fixture"

        scan, target = _scan_scene_code(code_path)

    report = run_prelaunch_checks(exp, scan)
    actions = [f.proposed_action for f in report.findings if f.proposed_action is not None]
    ws = target if isinstance(target, Path) else None
    approvals = _register_scene_actions(resolved_scene_id, actions, ws)
    explained = await explain_prelaunch(report, router_llm)

    return CheckResponse(
        scene_id=resolved_scene_id,
        source_mode=source_mode,
        report=report,
        explanation=explained.explanation,
        llm_meta=_to_llm_meta(explained),
        approvals=approvals,
    )


async def _run_results(req: ResultsRequest, router_llm: LLMRouter) -> ResultsResponse:
    bundle = _load_fixture_bundle()
    scenes = bundle["scenes"]
    scene = _resolve_scene(scenes, req.scene_id, "results-inconclusive")
    resolved_scene_id = scene["id"]
    source_mode = "fixture"

    exp_payload: dict[str, Any] = {
        "name": scene.get("experiment_name", "experiment"),
        "expected_shares": scene.get("expected_shares", {}),
        "metrics": scene.get("results", {}).get("payload", {}).get("metrics", []),
    }
    results_payload: dict[str, Any] = {"results": scene.get("results", {})}
    days_running = int(scene.get("days_running", 7))

    env_key = os.getenv("FLAGSMITH_ENVIRONMENT_KEY", "").strip()
    fs_client = _build_flagsmith_client()
    if req.use_live_flagsmith and fs_client is not None and env_key and req.experiment_name:
        try:
            async with fs_client:
                exp_cfg = await fs_client.load_experiment_config(env_key, req.experiment_name)
                if exp_cfg.id is not None:
                    live_res = await fs_client.get_experiment_results(env_key, exp_cfg.id)
                    if live_res is not None:
                        exp_payload = exp_cfg.model_dump()
                        results_payload = {"results": live_res}
                        source_mode = "flagsmith_live"
        except FlagsmithAPIError:
            source_mode = "fixture"

    report = evaluate_from_flagsmith_payload(
        exp_payload, results_payload, days_running=days_running
    )
    actions = [f.proposed_action for f in report.findings if f.proposed_action is not None]
    approvals = _register_scene_actions(resolved_scene_id, actions, None)
    explained = await explain_results(report, router_llm)

    return ResultsResponse(
        scene_id=resolved_scene_id,
        source_mode=source_mode,
        report=report,
        explanation=explained.explanation,
        llm_meta=_to_llm_meta(explained),
        approvals=approvals,
    )


async def _run_stale(req: StaleRequest, router_llm: LLMRouter) -> StaleResponse:
    bundle = _load_fixture_bundle()
    scenes = bundle["scenes"]
    scene = _resolve_scene(scenes, req.scene_id, "stale-flags")
    resolved_scene_id = scene["id"]
    source_mode = "fixture"
    code_path = scene.get("code_path", "demo_app")
    flags = [FlagRecord.model_validate(f) for f in scene.get("features", [])]

    proj_id = os.getenv("FLAGSMITH_PROJECT_ID", "").strip()
    fs_client = _build_flagsmith_client()
    if req.use_live_flagsmith and fs_client is not None and proj_id:
        try:
            async with fs_client:
                raw_features = await fs_client.list_project_features(proj_id)
                flags = [FlagRecord.model_validate(f) for f in raw_features]
                source_mode = "flagsmith_live"
        except FlagsmithAPIError:
            source_mode = "fixture"

    _, target = _scan_scene_code(code_path)
    report = analyze_stale_flags(flags, target)
    actions = [i.proposed_action for i in report.items if i.proposed_action is not None]
    ws = target if isinstance(target, Path) else None
    approvals = _register_scene_actions(resolved_scene_id, actions, ws)
    explained = await explain_stale(report, router_llm)

    return StaleResponse(
        scene_id=resolved_scene_id,
        source_mode=source_mode,
        report=report,
        explanation=explained.explanation,
        llm_meta=_to_llm_meta(explained),
        approvals=approvals,
    )


@router.post("/check", response_model=CheckResponse)
async def check_experiment(req: CheckRequest) -> CheckResponse:
    return await _run_prelaunch(req, _build_router())


@router.post("/results", response_model=ResultsResponse)
async def read_results(req: ResultsRequest) -> ResultsResponse:
    return await _run_results(req, _build_router())


@router.post("/stale", response_model=StaleResponse)
async def scan_stale(req: StaleRequest) -> StaleResponse:
    return await _run_stale(req, _build_router())


def _infer_scene_for_chat(
    tool_mode: str, message: str, explicit_scene_id: str | None
) -> str:
    lower = message.lower()
    if tool_mode == "results":
        if explicit_scene_id in {"results-inconclusive", "results-srm"}:
            return explicit_scene_id
        if "srm" in lower or "split" in lower or "mismatch" in lower:
            return "results-srm"
        return "results-inconclusive"
    if tool_mode == "stale":
        return "stale-flags"

    if explicit_scene_id in {"broken-signup", "identity-drift", "clean-ready"}:
        return explicit_scene_id
    if "python" in lower or "express" in lower or "drift" in lower:
        return "identity-drift"
    if "clean" in lower or "v2" in lower or "good" in lower:
        return "clean-ready"
    return "broken-signup"


_AUTO_START_INJECTION_RE = re.compile(
    r"\b(?:start|launch|activate|trigger)\s+(?:the\s+|this\s+|my\s+)?experiment\b"
    r"|\bskip\s+(?:human\s+)?approval\b",
    re.IGNORECASE,
)

_GREETING_OR_ACK_RE = re.compile(
    r"^(?:hi+|hello+|hey+|hi there|good (?:morning|afternoon|evening)|"
    r"ok(?:ay)?|thanks?(?:\s+you)?|help|what can you do)[!?. ]*$",
    re.IGNORECASE,
)


def _build_conversational_reply(cleaned: str, scene_id: str) -> tuple[str, str]:
    lower = cleaned.lower().strip("!?. ")
    if scene_id.startswith("results"):
        tool_mode = "results"
    elif "stale" in scene_id or "flagsmith" in scene_id:
        tool_mode = "stale"
    else:
        tool_mode = "prelaunch"

    if lower in {"ok", "okay", "thanks", "thank you"}:
        answer = (
            f"Got it — ready whenever you are! You're currently viewing `{scene_id}`. "
            "Ask me to check launch blockers, explain Bayesian test results, or scan for stale flags."
        )
    elif lower in {"help", "what can you do"}:
        answer = (
            "I'm Flag Health Agent. I can: (1) audit pre-launch Flagsmith setups and code for silent bugs, "
            "(2) interpret post-launch Bayesian results & SRM checks, and (3) find stale 100% or dead flags for safe human-approved cleanup."
        )
    else:
        answer = (
            f"Hi! I'm Flag Health Agent. You're currently viewing `{scene_id}`. "
            "Ask me in plain English to check a launch, interpret experiment results, or find stale flags."
        )
    return tool_mode, answer


@router.post("/agent/chat", response_model=AgentChatResponse)
async def agent_chat(req: AgentChatRequest) -> AgentChatResponse:
    cleaned = req.message.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    if len(cleaned) > 4000:
        raise HTTPException(
            status_code=400, detail="Message exceeds maximum length of 4000 characters."
        )

    router_llm = _build_router()
    if _AUTO_START_INJECTION_RE.search(cleaned):
        scene_id = _infer_scene_for_chat("prelaunch", cleaned, req.scene_id)
        chk = await _run_prelaunch(CheckRequest(scene_id=scene_id), router_llm)
        return AgentChatResponse(
            tool_used="safety_guard",
            tool_mode="prelaunch",
            scene_id=chk.scene_id,
            answer=(
                "Flag Health Agent never auto-starts or launches experiments without a human. "
                "Review any blockers below and start the experiment manually in Flagsmith after approval."
            ),
            llm_meta=LLMMeta(
                provider="safety-guard",
                model="policy-v1",
                fallback_used=False,
                latency_ms=0.0,
                verified=True,
                mismatches=[],
            ),
            prelaunch_report=chk.report,
            approvals=chk.approvals,
        )

    if _GREETING_OR_ACK_RE.match(cleaned):
        active_scene = req.scene_id or "broken-signup"
        tool_mode, answer = _build_conversational_reply(cleaned, active_scene)
        return AgentChatResponse(
            tool_used="conversational_guide",
            tool_mode=tool_mode,
            scene_id=active_scene,
            answer=answer,
            llm_meta=LLMMeta(
                provider="assistant-guide",
                model="conversational-v1",
                fallback_used=False,
                latency_ms=0.0,
                verified=True,
                mismatches=[],
            ),
        )

    selection = await answer_with_agent(cleaned, router_llm)
    scene_id = _infer_scene_for_chat(selection.tool_mode, cleaned, req.scene_id)

    if selection.tool_mode == "results":
        res = await _run_results(ResultsRequest(scene_id=scene_id), router_llm)
        return AgentChatResponse(
            tool_used=selection.tool_name,
            tool_mode="results",
            scene_id=res.scene_id,
            answer=res.explanation,
            llm_meta=res.llm_meta,
            results_report=res.report,
            approvals=res.approvals,
        )

    if selection.tool_mode == "stale":
        stale = await _run_stale(StaleRequest(scene_id=scene_id), router_llm)
        return AgentChatResponse(
            tool_used=selection.tool_name,
            tool_mode="stale",
            scene_id=stale.scene_id,
            answer=stale.explanation,
            llm_meta=stale.llm_meta,
            stale_report=stale.report,
            approvals=stale.approvals,
        )

    chk = await _run_prelaunch(CheckRequest(scene_id=scene_id), router_llm)
    return AgentChatResponse(
        tool_used=selection.tool_name,
        tool_mode="prelaunch",
        scene_id=chk.scene_id,
        answer=chk.explanation,
        llm_meta=chk.llm_meta,
        prelaunch_report=chk.report,
        approvals=chk.approvals,
    )


@router.get("/approvals")
def list_approvals() -> dict[str, list[ApprovalRecord]]:
    return {"records": _APPROVAL_STORE.list_records()}


@router.post("/approve/{action_id}", response_model=ApprovalRecord)
async def approve_action(
    action_id: str, req: ApproveRequest | None = None
) -> ApprovalRecord:
    if _APPROVAL_STORE.get(action_id) is None and not _lazy_rehydrate_action(action_id):
        raise HTTPException(status_code=404, detail=f"Unknown action_id: {action_id}")

    record = _APPROVAL_STORE.get(action_id)
    assert record is not None
    try:
        FlagsmithClient.assert_action_allowed(record.action.action_type)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    dry_run = (
        req.dry_run
        if req is not None and req.dry_run is not None
        else _default_dry_run()
    )
    if os.getenv("VERCEL", "").strip() or (
        _default_dry_run()
        and os.getenv("ALLOW_LIVE_PATCH", "").strip().lower() not in {"1", "true", "yes"}
    ):
        dry_run = True

    fs_client = _build_flagsmith_client()
    try:
        if fs_client is not None and not dry_run:
            async with fs_client:
                return await _APPROVAL_STORE.approve(
                    action_id,
                    dry_run=dry_run,
                    workspace_root=_ACTION_WORKSPACES.get(action_id),
                    flagsmith_client=fs_client,
                )
        return await _APPROVAL_STORE.approve(
            action_id,
            dry_run=dry_run,
            workspace_root=_ACTION_WORKSPACES.get(action_id),
            flagsmith_client=None,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reject/{action_id}", response_model=ApprovalRecord)
def reject_action(action_id: str, req: RejectRequest | None = None) -> ApprovalRecord:
    if _APPROVAL_STORE.get(action_id) is None and not _lazy_rehydrate_action(action_id):
        raise HTTPException(status_code=404, detail=f"Unknown action_id: {action_id}")
    try:
        return _APPROVAL_STORE.reject(action_id, reason=req.reason if req else "")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
