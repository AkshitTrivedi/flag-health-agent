"""Deterministic Stale & Dead Flag Finder (Tool 3) combining Flagsmith state + code refs."""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from checks.models import ProposedAction, Severity

DOCS_FLAGS = "https://docs.flagsmith.com/basic-features/managing-flags"
DOCS_STALE = "https://docs.flagsmith.com/advanced-use/flag-lifecycle"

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
_PYTHON_EXTS = {".py"}
_JS_TS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
_STALE_LIFECYCLE_STAGES = {"stale", "to_remove"}


class FlagRecord(BaseModel):
    """Feature flag metadata retrieved from Flagsmith Management API/MCP."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    feature_id: int | None = Field(
        default=None, validation_alias=AliasChoices("feature_id", "id")
    )
    enabled: bool = True
    is_archived: bool = False
    rollout_percentage: float = 100.0
    age_days: int = 0
    lifecycle_stage: str | None = Field(
        default=None, validation_alias=AliasChoices("lifecycle_stage", "stage")
    )
    is_active_experiment: bool = False
    default_value: Any = None


StaleStatus = Literal[
    "STALE_100_PCT",
    "DEAD_UNREFERENCED",
    "ACTIVE_EXPERIMENT",
    "HEALTHY",
]


class StaleFlagItem(BaseModel):
    """Audit result for a single non-archived feature flag."""

    flag_name: str
    status: StaleStatus
    severity: Severity
    age_days: int
    rollout_percentage: float
    code_refs: list[str]
    reason: str
    doc_url: str
    proposed_action: ProposedAction | None = None


class StaleFlagsReport(BaseModel):
    """Aggregated stale and dead flag audit across Flagsmith + codebase."""

    total_flags: int
    stale_count: int
    dead_count: int
    protected_count: int
    healthy_count: int
    items: list[StaleFlagItem]
    evidence: dict[str, Any] = Field(default_factory=dict)


def _strip_js_comments_keep_lines(source: str) -> str:
    """Replace // and /* */ comments with spaces while keeping line numbers intact."""
    result: list[str] = []
    i = 0
    n = len(source)
    in_quote: str | None = None

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if in_quote:
            result.append(ch)
            if ch == "\\" and i + 1 < n:
                result.append(nxt)
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in {"'", '"', "`"}:
            in_quote = ch
            result.append(ch)
            i += 1
            continue

        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                result.append(" ")
                i += 1
            continue

        if ch == "/" and nxt == "*":
            result.extend([" ", " "])
            i += 2
            while i < n:
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    result.extend([" ", " "])
                    i += 2
                    break
                result.append("\n" if source[i] == "\n" else " ")
                i += 1
            continue

        result.append(ch)
        i += 1

    return "".join(result)


def _collect_docstring_value_ids(tree: ast.AST) -> set[int]:
    """Identify AST Constant ids that represent Python module/class/function docstrings."""
    docstring_ids: set[int] = set()
    body_containers = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, body_containers) and node.body:
            first_stmt = node.body[0]
            if (
                isinstance(first_stmt, ast.Expr)
                and isinstance(first_stmt.value, ast.Constant)
                and isinstance(first_stmt.value.value, str)
            ):
                docstring_ids.add(id(first_stmt.value))
    return docstring_ids


def _scan_python_refs(
    rel_path: str,
    content: str,
    target_set: set[str],
    refs_by_flag: dict[str, set[str]],
) -> None:
    try:
        tree = ast.parse(content, filename=rel_path)
    except SyntaxError:
        return

    docstring_ids = _collect_docstring_value_ids(tree)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstring_ids
            and node.value in target_set
        ):
            refs_by_flag[node.value].add(f"{rel_path}:{getattr(node, 'lineno', 1)}")


def _scan_js_ts_refs(
    rel_path: str,
    content: str,
    pattern: re.Pattern[str],
    refs_by_flag: dict[str, set[str]],
) -> None:
    cleaned = _strip_js_comments_keep_lines(content)
    for match in pattern.finditer(cleaned):
        flag_name = match.group(2)
        line = cleaned.count("\n", 0, match.start()) + 1
        refs_by_flag[flag_name].add(f"{rel_path}:{line}")


def _load_sources(sources_or_root: Mapping[str, str] | Path | str) -> dict[str, str]:
    if isinstance(sources_or_root, Mapping):
        return {Path(k).as_posix(): v for k, v in sorted(sources_or_root.items())}

    base = Path(sources_or_root)
    if not base.exists():
        return {}

    sources: dict[str, str] = {}
    allowed_exts = _PYTHON_EXTS | _JS_TS_EXTS
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in allowed_exts:
            continue
        rel = path.relative_to(base).as_posix()
        sources[rel] = path.read_text(encoding="utf-8", errors="replace")
    return sources


def find_flag_references(
    sources_or_root: Mapping[str, str] | Path | str,
    flag_names: Sequence[str],
) -> dict[str, list[str]]:
    """Find exact string-literal references to known flag names in Python and JS/TS code."""
    unique_names = list(dict.fromkeys(flag_names))
    if not unique_names:
        return {}

    refs_by_flag: dict[str, set[str]] = {name: set() for name in unique_names}
    target_set = set(unique_names)
    # Match longest flag names first inside exact quotes so partial substrings cannot mis-match.
    escaped = "|".join(re.escape(name) for name in sorted(unique_names, key=len, reverse=True))
    js_pattern = re.compile(rf"(['\"`])({escaped})\1")

    for rel_path, content in _load_sources(sources_or_root).items():
        suffix = Path(rel_path).suffix.lower()
        if suffix in _PYTHON_EXTS:
            _scan_python_refs(rel_path, content, target_set, refs_by_flag)
        elif suffix in _JS_TS_EXTS:
            _scan_js_ts_refs(rel_path, content, js_pattern, refs_by_flag)

    return {name: sorted(refs_by_flag[name]) for name in unique_names}


def _archive_action(flag: FlagRecord, description: str) -> ProposedAction:
    return ProposedAction(
        action_id=f"archive-{flag.name}",
        action_type="archive_flag",
        label=f"Archive '{flag.name}'",
        description=description,
        target=flag.name,
        payload={"flag_name": flag.name, "feature_id": flag.feature_id},
        requires_human_approval=True,
    )


def analyze_stale_flags(
    flags: Sequence[FlagRecord],
    sources_or_root: Mapping[str, str] | Path | str,
    *,
    stale_age_days: int = 30,
) -> StaleFlagsReport:
    """Classify non-archived flags into STALE_100_PCT, DEAD_UNREFERENCED, ACTIVE_EXPERIMENT, or HEALTHY."""
    active_flags = [flag for flag in flags if not flag.is_archived]
    refs_by_flag = find_flag_references(sources_or_root, [flag.name for flag in active_flags])

    items: list[StaleFlagItem] = []
    stale_count = 0
    dead_count = 0
    protected_count = 0
    healthy_count = 0

    for flag in active_flags:
        code_refs = refs_by_flag.get(flag.name, [])
        stage = (flag.lifecycle_stage or "").strip().lower()

        if flag.is_active_experiment:
            protected_count += 1
            items.append(
                StaleFlagItem(
                    flag_name=flag.name,
                    status="ACTIVE_EXPERIMENT",
                    severity=Severity.OK,
                    age_days=flag.age_days,
                    rollout_percentage=flag.rollout_percentage,
                    code_refs=code_refs,
                    reason=(
                        f"Flag '{flag.name}' is attached to an active experiment and is protected "
                        "from stale archival."
                    ),
                    doc_url=DOCS_FLAGS,
                    proposed_action=None,
                )
            )
            continue

        if not code_refs:
            dead_count += 1
            items.append(
                StaleFlagItem(
                    flag_name=flag.name,
                    status="DEAD_UNREFERENCED",
                    severity=Severity.WARNING,
                    age_days=flag.age_days,
                    rollout_percentage=flag.rollout_percentage,
                    code_refs=[],
                    reason=(
                        f"Flag '{flag.name}' has 0 code references in the scanned codebase "
                        "and appears safe to archive."
                    ),
                    doc_url=DOCS_STALE,
                    proposed_action=_archive_action(
                        flag,
                        f"Archive unreferenced flag '{flag.name}' in Flagsmith (requires human approval).",
                    ),
                )
            )
            continue

        is_stale_100 = (
            flag.enabled
            and flag.rollout_percentage >= 100.0
            and (flag.age_days >= stale_age_days or stage in _STALE_LIFECYCLE_STAGES)
        )
        if is_stale_100:
            stale_count += 1
            items.append(
                StaleFlagItem(
                    flag_name=flag.name,
                    status="STALE_100_PCT",
                    severity=Severity.WARNING,
                    age_days=flag.age_days,
                    rollout_percentage=flag.rollout_percentage,
                    code_refs=code_refs,
                    reason=(
                        f"Flag '{flag.name}' is enabled at {flag.rollout_percentage:g}% rollout "
                        f"(age {flag.age_days} days, stage '{flag.lifecycle_stage or 'none'}') "
                        f"with {len(code_refs)} code reference(s) ready for cleanup."
                    ),
                    doc_url=DOCS_STALE,
                    proposed_action=_archive_action(
                        flag,
                        (
                            f"Remove {len(code_refs)} code reference(s) for 100%-rolled-out flag "
                            f"'{flag.name}' and archive in Flagsmith (requires human approval)."
                        ),
                    ),
                )
            )
            continue

        healthy_count += 1
        items.append(
            StaleFlagItem(
                flag_name=flag.name,
                status="HEALTHY",
                severity=Severity.OK,
                age_days=flag.age_days,
                rollout_percentage=flag.rollout_percentage,
                code_refs=code_refs,
                reason=(
                    f"Flag '{flag.name}' is actively referenced ({len(code_refs)} ref(s)) "
                    f"at {flag.rollout_percentage:g}% rollout (age {flag.age_days} days)."
                ),
                doc_url=DOCS_FLAGS,
                proposed_action=None,
            )
        )

    total_flags = len(active_flags)
    all_files = sorted({ref for item in items for ref in item.code_refs})
    all_flags = [item.flag_name for item in items]
    numbers = list(
        dict.fromkeys(
            [
                str(total_flags),
                str(stale_count),
                str(dead_count),
                str(protected_count),
                str(healthy_count),
                str(stale_age_days),
                *[str(item.age_days) for item in items],
                *[f"{item.rollout_percentage:g}" for item in items],
                *[f"{item.rollout_percentage:.1f}" for item in items],
            ]
        )
    )

    return StaleFlagsReport(
        total_flags=total_flags,
        stale_count=stale_count,
        dead_count=dead_count,
        protected_count=protected_count,
        healthy_count=healthy_count,
        items=items,
        evidence={
            "files": all_files,
            "flags": all_flags,
            "numbers": numbers,
        },
    )
