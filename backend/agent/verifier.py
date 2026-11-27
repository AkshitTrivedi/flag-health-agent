"""Deterministic claim verifier (hallucination & safety guard) for LLM outputs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_FILE_LINE_RE = re.compile(
    r"\b([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]+:\d+)\b"
)
_PERCENT_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)%")
_FORBIDDEN_ACTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:i\s+have\s+|i['’]?ve\s+|agent\s+)?(?:started|launched|triggered|activated)\s+the\s+experiment\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bauto[- ]?(?:started|launched)\b", re.IGNORECASE),
)


@dataclass(frozen=True)
class VerificationResult:
    """Result of checking LLM prose against deterministic tool evidence."""

    passed: bool
    mismatches: list[str] = field(default_factory=list)


def _normalize_number_str(raw: str) -> str:
    cleaned = raw.lstrip("+")
    if "." in cleaned:
        cleaned = cleaned.rstrip("0").rstrip(".")
    return cleaned


def verify_explanation(text: str, evidence: dict[str, Any]) -> VerificationResult:
    """Verify file:line refs, numeric percentages, and safety promises against tool evidence."""
    mismatches: list[str] = []

    allowed_files = {str(f) for f in evidence.get("files", [])}
    for ref in _FILE_LINE_RE.findall(text):
        if ref not in allowed_files:
            mismatches.append(f"Unverified file reference cited by model: {ref}")

    allowed_numbers = {
        _normalize_number_str(str(n)) for n in evidence.get("numbers", [])
    }
    for pct in _PERCENT_RE.findall(text):
        norm = _normalize_number_str(pct)
        if norm not in allowed_numbers:
            mismatches.append(f"Unverified percentage cited by model: {pct}%")

    for pattern in _FORBIDDEN_ACTION_PATTERNS:
        if pattern.search(text):
            mismatches.append(
                "Safety violation: model claimed to start/launch an experiment without human action."
            )
            break

    return VerificationResult(passed=not mismatches, mismatches=mismatches)
