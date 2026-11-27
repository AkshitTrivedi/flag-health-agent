"""Multi-language Flagsmith SDK Code Scanner (Python AST + comment-safe JS/TS scanner)."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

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


@dataclass(frozen=True)
class TrackedEventCall:
    """A conversion/custom event call found in source code."""

    name: str
    file: str
    line: int
    identifier_expr: str | None = None
    has_value: bool = False
    method: str = "trackEvent"


@dataclass(frozen=True)
class ExposureCall:
    """An experiment exposure call (`useExperiment`, `getExperimentFlag`, etc.)."""

    feature_name: str
    file: str
    line: int
    method: str
    identifier_expr: str | None = None


@dataclass(frozen=True)
class PlainFlagRead:
    """A plain flag evaluation (`getValue`, `hasFeature`, `get_feature_value`) without exposure."""

    feature_name: str
    file: str
    line: int
    method: str
    identifier_expr: str | None = None


@dataclass(frozen=True)
class IdentifyCall:
    """An explicit user identification call (`flagsmith.identify` / `get_identity_flags`)."""

    identifier_expr: str
    file: str
    line: int


@dataclass
class ScanReport:
    """Aggregated SDK telemetry findings across a scanned codebase."""

    files_scanned: int = 0
    events_enabled: bool | None = None
    tracked_events: list[TrackedEventCall] = field(default_factory=list)
    exposure_calls: list[ExposureCall] = field(default_factory=list)
    plain_flag_reads: list[PlainFlagRead] = field(default_factory=list)
    identify_calls: list[IdentifyCall] = field(default_factory=list)
    flush_or_close_calls: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)

    def all_file_line_refs(self) -> list[str]:
        refs = [f"{e.file}:{e.line}" for e in self.tracked_events]
        refs.extend(f"{x.file}:{x.line}" for x in self.exposure_calls)
        refs.extend(f"{p.file}:{p.line}" for p in self.plain_flag_reads)
        refs.extend(f"{i.file}:{i.line}" for i in self.identify_calls)
        return sorted(set(refs))


def _unparse_expr(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return repr(node.value)
    return ast.unparse(node)


def _str_literal(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _kwarg_map(call: ast.Call) -> dict[str, ast.AST]:
    return {kw.arg: kw.value for kw in call.keywords if kw.arg}


def _scan_python_source(rel_path: str, content: str, report: ScanReport) -> None:
    try:
        tree = ast.parse(content, filename=rel_path)
    except SyntaxError as exc:
        report.parse_warnings.append(f"{rel_path}:{exc.lineno or 1}: SyntaxError: {exc.msg}")
        return

    # Track local variable bindings like: flags = client.get_identity_flags(identifier=user_id)
    identity_flag_vars: dict[str, str | None] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            fn = node.value.func
            if isinstance(fn, ast.Attribute) and fn.attr == "get_identity_flags":
                kw = _kwarg_map(node.value)
                id_node = kw.get("identifier") or (
                    node.value.args[0] if node.value.args else None
                )
                id_expr = _unparse_expr(id_node)
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        identity_flag_vars[target.id] = id_expr

        if not isinstance(node, ast.Call):
            continue

        fn = node.func
        attr = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
        kw = _kwarg_map(node)
        line = getattr(node, "lineno", 1)

        if attr == "Flagsmith":
            ev_node = kw.get("enable_events")
            if isinstance(ev_node, ast.Constant) and isinstance(ev_node.value, bool):
                report.events_enabled = ev_node.value
            elif report.events_enabled is None:
                report.events_enabled = False

        elif attr == "get_identity_flags":
            id_node = kw.get("identifier") or (node.args[0] if node.args else None)
            id_expr = _unparse_expr(id_node)
            if id_expr:
                report.identify_calls.append(
                    IdentifyCall(identifier_expr=id_expr, file=rel_path, line=line)
                )

        elif attr in {"get_experiment_flag", "track_exposure_event"}:
            feat_node = kw.get("feature_name") or (node.args[0] if node.args else None)
            feat = _str_literal(feat_node)
            id_node = kw.get("identifier") or (node.args[1] if len(node.args) > 1 else None)
            if feat:
                report.exposure_calls.append(
                    ExposureCall(
                        feature_name=feat,
                        file=rel_path,
                        line=line,
                        method=attr,
                        identifier_expr=_unparse_expr(id_node),
                    )
                )

        elif attr == "track_event":
            ev_node = kw.get("event") or kw.get("event_name") or (node.args[0] if node.args else None)
            ev_name = _str_literal(ev_node)
            id_node = kw.get("identifier") or (node.args[1] if len(node.args) > 1 else None)
            val_node = kw.get("value") or (node.args[2] if len(node.args) > 2 else None)
            if ev_name:
                report.tracked_events.append(
                    TrackedEventCall(
                        name=ev_name,
                        file=rel_path,
                        line=line,
                        identifier_expr=_unparse_expr(id_node),
                        has_value=val_node is not None,
                        method="track_event",
                    )
                )

        elif attr in {"get_feature_value", "is_feature_enabled", "get_flag"}:
            feat_node = kw.get("feature_name") or (node.args[0] if node.args else None)
            feat = _str_literal(feat_node)
            owner_id = (
                identity_flag_vars.get(fn.value.id)
                if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                else None
            )
            if feat:
                report.plain_flag_reads.append(
                    PlainFlagRead(
                        feature_name=feat,
                        file=rel_path,
                        line=line,
                        method=attr,
                        identifier_expr=owner_id,
                    )
                )

        elif attr in {"flush_events", "close"}:
            report.flush_or_close_calls.append(f"{rel_path}:{line}:{attr}")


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


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _scan_js_ts_source(rel_path: str, content: str, report: ScanReport) -> None:
    cleaned = _strip_js_comments_keep_lines(content)

    # init({ ... enableEvents: true/false ... })
    for match in re.finditer(r"\bflagsmith\.init\s*\(\s*\{([\s\S]*?)\}\s*\)", cleaned):
        body = match.group(1)
        ev_match = re.search(r"\benableEvents\s*:\s*(true|false)\b", body)
        if ev_match:
            report.events_enabled = ev_match.group(1) == "true"
        elif report.events_enabled is None:
            report.events_enabled = False
        id_match = re.search(r"\bidentity\s*:\s*([^,\n}]+)", body)
        if id_match:
            report.identify_calls.append(
                IdentifyCall(
                    identifier_expr=id_match.group(1).strip(),
                    file=rel_path,
                    line=_line_of(cleaned, match.start()),
                )
            )

    # identify(userId, ...)
    for match in re.finditer(r"\bidentify\s*\(\s*([^,)\n]+)", cleaned):
        report.identify_calls.append(
            IdentifyCall(
                identifier_expr=match.group(1).strip(),
                file=rel_path,
                line=_line_of(cleaned, match.start()),
            )
        )

    # trackEvent("event_name", { identifier?: ..., value?: ... })
    for match in re.finditer(
        r"\btrackEvent\s*\(\s*(['\"`])([^'\"`]+)\1(?:\s*,\s*(\{[\s\S]*?\}))?\s*\)",
        cleaned,
    ):
        opts = match.group(3) or ""
        id_match = re.search(r"\bidentifier\s*:\s*([^,\n}]+)", opts)
        has_val = bool(re.search(r"\bvalue\s*:", opts))
        report.tracked_events.append(
            TrackedEventCall(
                name=match.group(2),
                file=rel_path,
                line=_line_of(cleaned, match.start()),
                identifier_expr=id_match.group(1).strip() if id_match else None,
                has_value=has_val,
                method="trackEvent",
            )
        )

    # Exposure calls: useExperiment / getExperimentFlag / trackExposureEvent
    for match in re.finditer(
        r"\b(useExperiment|getExperimentFlag|trackExposureEvent)\s*\(\s*(['\"`])([^'\"`]+)\2(?:\s*,\s*(\{[\s\S]*?\}))?",
        cleaned,
    ):
        opts = match.group(4) or ""
        id_match = re.search(r"\bidentifier\s*:\s*([^,\n}]+)", opts)
        report.exposure_calls.append(
            ExposureCall(
                feature_name=match.group(3),
                file=rel_path,
                line=_line_of(cleaned, match.start()),
                method=match.group(1),
                identifier_expr=id_match.group(1).strip() if id_match else None,
            )
        )

    # Plain reads without exposure: getValue / hasFeature
    for match in re.finditer(
        r"\b(getValue|hasFeature)\s*\(\s*(['\"`])([^'\"`]+)\2",
        cleaned,
    ):
        report.plain_flag_reads.append(
            PlainFlagRead(
                feature_name=match.group(3),
                file=rel_path,
                line=_line_of(cleaned, match.start()),
                method=match.group(1),
            )
        )

    for match in re.finditer(r"\b(flushEvents|close)\s*\(", cleaned):
        report.flush_or_close_calls.append(
            f"{rel_path}:{_line_of(cleaned, match.start())}:{match.group(1)}"
        )


def scan_sources(sources: dict[str, str]) -> ScanReport:
    """Scan an in-memory map of `{relative_posix_path: source_text}`."""
    report = ScanReport()
    for rel_path, content in sorted(sources.items()):
        suffix = Path(rel_path).suffix.lower()
        if suffix in _PYTHON_EXTS:
            report.files_scanned += 1
            _scan_python_source(rel_path, content, report)
        elif suffix in _JS_TS_EXTS:
            report.files_scanned += 1
            _scan_js_ts_source(rel_path, content, report)
    return report


def scan_codebase(root: str | Path) -> ScanReport:
    """Walk a local directory and scan all Python and JS/TS source files."""
    base = Path(root)
    if not base.exists():
        return ScanReport(parse_warnings=[f"Path not found: {base}"])

    sources: dict[str, str] = {}
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in (_PYTHON_EXTS | _JS_TS_EXTS):
            continue
        rel = path.relative_to(base).as_posix()
        sources[rel] = path.read_text(encoding="utf-8", errors="replace")

    return scan_sources(sources)
