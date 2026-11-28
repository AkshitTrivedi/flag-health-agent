"""Human-in-the-loop approval store with dry-run defaults, diff previews, and path safety."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from checks.models import ProposedAction
from flagsmith_client import FlagsmithClient

ApprovalStatus = Literal["pending", "approved_dry_run", "approved_applied", "rejected"]

_EXPOSURE_METHOD_MAP: dict[str, str] = {
    "getValue": "getExperimentFlag",
    "hasFeature": "getExperimentFlag",
    "get_feature_value": "get_experiment_flag",
    "is_feature_enabled": "get_experiment_flag",
    "get_flag": "get_experiment_flag",
}
_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    ".next",
    "__pycache__",
    "dist",
    "build",
}
_SDK_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py"}


class ApprovalRecord(BaseModel):
    """Tracked state and audit log for a proposed remediation action."""

    action_id: str
    scene_id: str
    action: ProposedAction
    status: ApprovalStatus
    dry_run: bool
    created_at: str
    decided_at: str | None = None
    diff_preview: str
    audit_message: str = ""
    executed: bool = False
    pr_url: str | None = None


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _infer_exposure_method(action: ProposedAction) -> str:
    payload = action.payload
    explicit = payload.get("new_method")
    if explicit:
        return str(explicit)
    old_method = str(payload.get("old_method", ""))
    if old_method in _EXPOSURE_METHOD_MAP:
        return _EXPOSURE_METHOD_MAP[old_method]
    file_ref = str(payload.get("file") or action.target)
    return "get_experiment_flag" if file_ref.endswith(".py") else "getExperimentFlag"


def _build_diff_preview(action: ProposedAction) -> str:
    p = action.payload
    kind = action.action_type

    if kind == "replace_event_name":
        file_ref = p.get("file") or action.target
        line = p.get("line", "?")
        old_ev = p.get("old_event", "<old_event>")
        new_ev = p.get("new_event", "<new_event>")
        return (
            f"--- a/{file_ref}:{line}\n"
            f"+++ b/{file_ref}:{line}\n"
            f'- "{old_ev}"\n'
            f'+ "{new_ev}"'
        )

    if kind == "add_exposure_call":
        file_ref = p.get("file") or action.target
        line = p.get("line", "?")
        feat = p.get("feature_name", "<feature>")
        old_m = p.get("old_method", "getValue")
        new_m = _infer_exposure_method(action)
        return (
            f"--- a/{file_ref}:{line}\n"
            f"+++ b/{file_ref}:{line}\n"
            f'- {old_m}("{feat}")\n'
            f'+ {new_m}("{feat}")'
        )

    if kind == "enable_events":
        file_ref = p.get("file") or action.target
        if str(file_ref).endswith(".py"):
            return (
                f"--- a/{file_ref}\n"
                f"+++ b/{file_ref}\n"
                "- Flagsmith(..., enable_events=False)\n"
                "+ Flagsmith(..., enable_events=True)"
            )
        return (
            f"--- a/{file_ref}\n"
            f"+++ b/{file_ref}\n"
            "- flagsmith.init({ enableEvents: false })\n"
            "+ flagsmith.init({ enableEvents: true })"
        )

    if kind == "update_hypothesis":
        exp_name = p.get("experiment_name") or action.target
        old_hyp = p.get("old_hypothesis", "<incomplete hypothesis>")
        new_hyp = p.get("hypothesis", "")
        return (
            f"--- flagsmith/experiment/{exp_name}\n"
            f"+++ flagsmith/experiment/{exp_name}\n"
            f'- hypothesis: "{old_hyp}"\n'
            f'+ hypothesis: "{new_hyp}"'
        )

    if kind == "archive_flag":
        flag_name = p.get("feature_name") or action.target
        return (
            f"--- flagsmith/feature/{flag_name}\n"
            f"+++ flagsmith/feature/{flag_name}\n"
            "- is_archived: false\n"
            "+ is_archived: true"
        )

    return (
        f"--- {action.target}\n"
        f"+++ {action.target}\n"
        f"- action_type: {action.action_type}\n"
        f"+ payload: {p}"
    )


def _append_audit(existing: str, entry: str) -> str:
    return f"{existing}\n{entry}" if existing else entry


def _resolve_workspace_file(workspace_root: Path | None, raw_path: str) -> Path:
    if workspace_root is None:
        raise ValueError("workspace_root is required when applying file modifications.")
    if not raw_path or not raw_path.strip():
        raise ValueError("Target file path cannot be empty.")

    rel_or_abs = Path(raw_path)
    if ".." in rel_or_abs.parts:
        raise ValueError(f"Path traversal ('..') is forbidden: {raw_path}")

    root = workspace_root.resolve()
    candidate = (
        rel_or_abs.resolve()
        if rel_or_abs.is_absolute()
        else (root / rel_or_abs).resolve()
    )
    if candidate == root or not candidate.is_relative_to(root):
        raise ValueError(f"Target path resolves outside workspace root: {raw_path}")
    if not candidate.is_file():
        raise FileNotFoundError(f"Target file not found inside workspace: {raw_path}")
    return candidate


def _replace_on_lines(
    text: str,
    line_hint: int | None,
    replacer: re.Pattern[str] | str,
    replacement: str | Callable[[re.Match[str]], str],
    *,
    fallback_contains: str | None = None,
) -> tuple[str, bool]:
    lines = text.splitlines(keepends=True)
    if not lines:
        return text, False

    def _sub_line(src: str) -> tuple[str, bool]:
        if isinstance(replacer, re.Pattern):
            updated, count = replacer.subn(replacement, src, count=1)
            return updated, count > 0
        if isinstance(replacement, str) and replacer in src:
            return src.replace(replacer, replacement, 1), True
        return src, False

    if line_hint is not None and 1 <= line_hint <= len(lines):
        updated_line, changed = _sub_line(lines[line_hint - 1])
        if changed:
            lines[line_hint - 1] = updated_line
            return "".join(lines), True

    start_idx = max(0, (line_hint or 1) - 1)
    search_order = list(range(start_idx, len(lines))) + list(range(start_idx))
    for idx in search_order:
        if fallback_contains and fallback_contains not in lines[idx]:
            continue
        updated_line, changed = _sub_line(lines[idx])
        if changed:
            lines[idx] = updated_line
            return "".join(lines), True

    return text, False


def _apply_replace_event_name(action: ProposedAction, workspace_root: Path | None) -> str:
    p = action.payload
    raw_path = str(p.get("file") or action.target)
    file_path = _resolve_workspace_file(workspace_root, raw_path)

    old_event = str(p.get("old_event", ""))
    new_event = str(p.get("new_event", ""))
    if not old_event or not new_event:
        raise ValueError("replace_event_name requires 'old_event' and 'new_event' in payload.")

    line_hint = int(p["line"]) if p.get("line") is not None else None
    text = file_path.read_text(encoding="utf-8")

    quoted_re = re.compile(rf"(['\"`]){re.escape(old_event)}\1")
    updated_text, changed = _replace_on_lines(
        text,
        line_hint,
        quoted_re,
        lambda m: f"{m.group(1)}{new_event}{m.group(1)}",
    )
    if not changed:
        updated_text, changed = _replace_on_lines(text, line_hint, old_event, new_event)
    if not changed:
        raise ValueError(f"Could not find event '{old_event}' in {raw_path}")

    file_path.write_text(updated_text, encoding="utf-8")
    return f"Replaced '{old_event}' -> '{new_event}' in {raw_path}"


def _apply_add_exposure_call(action: ProposedAction, workspace_root: Path | None) -> str:
    p = action.payload
    raw_path = str(p.get("file") or action.target)
    file_path = _resolve_workspace_file(workspace_root, raw_path)

    old_method = str(p.get("old_method", ""))
    new_method = _infer_exposure_method(action)
    feature_name = str(p.get("feature_name", "")) or None
    line_hint = int(p["line"]) if p.get("line") is not None else None

    if not old_method:
        candidates = "|".join(re.escape(m) for m in _EXPOSURE_METHOD_MAP)
        pattern = re.compile(rf"\b({candidates})\b")
    else:
        pattern = re.compile(rf"\b{re.escape(old_method)}\b")

    text = file_path.read_text(encoding="utf-8")
    updated, changed = _replace_on_lines(
        text,
        line_hint,
        pattern,
        new_method,
        fallback_contains=feature_name,
    )
    if not changed:
        raise ValueError(
            f"Could not locate plain flag read '{old_method or 'method'}' in {raw_path}"
        )
    file_path.write_text(updated, encoding="utf-8")
    return f"Updated flag read to '{new_method}' in {raw_path}"


def _patch_enable_events_text(text: str, is_python: bool) -> tuple[str, bool]:
    if is_python:
        updated, count = re.subn(
            r"\benable_events\s*=\s*False\b", "enable_events=True", text, count=1
        )
        if count > 0:
            return updated, True
        updated, count = re.subn(
            r"(\bFlagsmith\s*\(\s*)",
            lambda m: f"{m.group(1)}enable_events=True, ",
            text,
            count=1,
        )
        return updated, count > 0

    updated, count = re.subn(
        r"\benableEvents\s*:\s*false\b", "enableEvents: true", text, count=1
    )
    if count > 0:
        return updated, True

    def _insert_js_option(match: re.Match[str]) -> str:
        prefix = match.group(0)
        if "\n" in prefix:
            indent_match = re.search(r"\n([ \t]*)$", prefix)
            indent = indent_match.group(1) if indent_match else "  "
            return f"{prefix}enableEvents: true,\n{indent}"
        return f"{prefix}enableEvents: true, "

    updated, count = re.subn(
        r"\bflagsmith\.init\s*\(\s*\{[ \t]*(?:\r?\n[ \t]*)?",
        _insert_js_option,
        text,
        count=1,
    )
    return updated, count > 0


def _apply_enable_events(action: ProposedAction, workspace_root: Path | None) -> str:
    p = action.payload
    explicit_file = p.get("file") or (
        action.target if action.target and action.target != "sdk_init" else None
    )

    candidates: list[Path] = []
    if explicit_file:
        candidates.append(_resolve_workspace_file(workspace_root, str(explicit_file)))
    else:
        if workspace_root is None:
            raise ValueError("workspace_root is required when applying enable_events.")
        root = workspace_root.resolve()
        for path in sorted(root.rglob("*")):
            if not path.is_file() or any(part in _SKIP_DIRS for part in path.parts):
                continue
            if path.suffix.lower() in _SDK_EXTENSIONS:
                candidates.append(path)

    for candidate in candidates:
        text = candidate.read_text(encoding="utf-8")
        updated, changed = _patch_enable_events_text(
            text, is_python=(candidate.suffix.lower() == ".py")
        )
        if changed:
            candidate.write_text(updated, encoding="utf-8")
            rel = (
                candidate.relative_to(workspace_root.resolve()).as_posix()
                if workspace_root
                else candidate.name
            )
            return f"Enabled Flagsmith event tracking in {rel}"

    raise ValueError("Could not locate Flagsmith SDK init call to enable events.")


class ApprovalStore:
    """In-memory store managing proposed fixes, diff previews, dry-run approvals, and audit trails."""

    def __init__(self) -> None:
        self._records: dict[str, ApprovalRecord] = {}

    def register_actions(
        self, scene_id: str, actions: list[ProposedAction]
    ) -> list[ApprovalRecord]:
        """Register proposed actions as pending approvals with generated diff previews."""
        now = _utc_now_iso()
        created: list[ApprovalRecord] = []
        for action in actions:
            record = ApprovalRecord(
                action_id=action.action_id,
                scene_id=scene_id,
                action=action,
                status="pending",
                dry_run=True,
                created_at=now,
                decided_at=None,
                diff_preview=_build_diff_preview(action),
                audit_message="",
                executed=False,
            )
            self._records[action.action_id] = record
            created.append(record)
        return created

    def get(self, action_id: str) -> ApprovalRecord | None:
        """Return an approval record by action ID, or None if missing."""
        return self._records.get(action_id)

    def list_records(self) -> list[ApprovalRecord]:
        """Return all registered approval records in registration order."""
        return list(self._records.values())

    async def approve(
        self,
        action_id: str,
        *,
        dry_run: bool = True,
        workspace_root: Path | None = None,
        flagsmith_client: FlagsmithClient | None = None,
    ) -> ApprovalRecord:
        """Approve an action in dry-run (default, no mutation) or live execution mode."""
        record = self._records.get(action_id)
        if record is None:
            raise KeyError(f"Unknown action_id: {action_id}")

        action = record.action
        FlagsmithClient.assert_action_allowed(action.action_type)

        if record.status != "pending":
            raise ValueError(
                f"Action '{action_id}' is already '{record.status}' and cannot be approved again."
            )

        if dry_run:
            ts = _utc_now_iso()
            updated = record.model_copy(
                update={
                    "status": "approved_dry_run",
                    "dry_run": True,
                    "decided_at": ts,
                    "executed": False,
                    "audit_message": _append_audit(
                        record.audit_message,
                        f"[{ts}] DRY-RUN approved '{action.label}' (no files or Flagsmith state modified).",
                    ),
                }
            )
            self._records[action_id] = updated
            return updated

        detail = await self._execute_live_action(
            action,
            workspace_root=workspace_root,
            flagsmith_client=flagsmith_client,
        )
        pr_url: str | None = None
        if action.action_type in {"replace_event_name", "add_exposure_call", "enable_events"}:
            import os

            from agent.github_pr import GitHubPRError, create_fix_pull_request

            gh_token = os.getenv("GITHUB_TOKEN", "").strip()
            gh_repo = os.getenv("GITHUB_REPO", "").strip()
            if gh_token and gh_repo and workspace_root is not None:
                raw_target = action.target
                if raw_target == "sdk_init":
                    for candidate in ("src/initFlagsmith.ts", "initFlagsmith.py"):
                        if (workspace_root / candidate).is_file():
                            raw_target = candidate
                            break
                target_file = (workspace_root / raw_target).resolve()
                if target_file.is_file():
                    try:
                        repo_root = Path(__file__).resolve().parents[2]
                        rel_path = target_file.relative_to(repo_root).as_posix()
                        pr_url = await create_fix_pull_request(
                            token=gh_token,
                            repo=gh_repo,
                            file_path=rel_path,
                            new_content=target_file.read_text(encoding="utf-8"),
                            title=f"fix(flag-health): {action.label}",
                            body=f"Human-approved fix via Flag Health Agent.\n\n{detail}",
                        )
                        detail = f"{detail} | PR opened: {pr_url}"
                    except (GitHubPRError, ValueError) as exc:
                        detail = f"{detail} | PR creation failed: {exc}"

        ts = _utc_now_iso()
        updated = record.model_copy(
            update={
                "status": "approved_applied",
                "dry_run": False,
                "decided_at": ts,
                "executed": True,
                "pr_url": pr_url,
                "audit_message": _append_audit(
                    record.audit_message,
                    f"[{ts}] APPLIED '{action.label}': {detail}",
                ),
            }
        )
        self._records[action_id] = updated
        return updated

    async def _execute_live_action(
        self,
        action: ProposedAction,
        *,
        workspace_root: Path | None,
        flagsmith_client: FlagsmithClient | None,
    ) -> str:
        kind = action.action_type
        payload = action.payload

        if kind == "replace_event_name":
            return _apply_replace_event_name(action, workspace_root)
        if kind == "add_exposure_call":
            return _apply_add_exposure_call(action, workspace_root)
        if kind == "enable_events":
            return _apply_enable_events(action, workspace_root)

        if kind == "update_hypothesis":
            hypothesis = str(payload.get("hypothesis", ""))
            env_key = payload.get("environment_key")
            exp_id = payload.get("experiment_id")
            if flagsmith_client is not None and env_key and exp_id is not None:
                await flagsmith_client.patch_experiment_hypothesis(
                    str(env_key), exp_id, hypothesis
                )
                return f"Updated hypothesis on Flagsmith experiment {exp_id}."
            return "Recorded hypothesis update locally (no Flagsmith client/IDs provided)."

        if kind == "archive_flag":
            import os

            project_id = payload.get("project_id") or os.getenv("FLAGSMITH_PROJECT_ID")
            feature_id = payload.get("feature_id")
            if (
                flagsmith_client is not None
                and project_id is not None
                and feature_id is not None
            ):
                await flagsmith_client.archive_feature(project_id, feature_id)
                return f"Archived feature {feature_id} in Flagsmith project {project_id}."
            return "Recorded flag archive locally (no Flagsmith client/IDs provided)."

        raise ValueError(f"Unsupported action_type: {kind}")

    def reject(self, action_id: str, reason: str = "") -> ApprovalRecord:
        """Mark a proposed action as rejected and append an audit trail message."""
        record = self._records.get(action_id)
        if record is None:
            raise KeyError(f"Unknown action_id: {action_id}")
        if record.status != "pending":
            raise ValueError(
                f"Action '{action_id}' is already '{record.status}' and cannot be rejected."
            )

        ts = _utc_now_iso()
        suffix = f": {reason}" if reason.strip() else "."
        updated = record.model_copy(
            update={
                "status": "rejected",
                "decided_at": ts,
                "executed": False,
                "audit_message": _append_audit(
                    record.audit_message,
                    f"[{ts}] REJECTED '{record.action.label}'{suffix}",
                ),
            }
        )
        self._records[action_id] = updated
        return updated
