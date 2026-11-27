"""TDD (RED): Unit tests for the deterministic claim verifier (hallucination guard)."""

from __future__ import annotations

from agent.verifier import VerificationResult, verify_explanation


def test_verifier_passes_when_claims_match_tool_evidence() -> None:
    evidence = {
        "files": ["src/signup.ts:42", "src/Button.tsx:18"],
        "events": ["signup_completed", "signup_complete"],
        "numbers": ["2", "7", "11", "-3", "14"],
    }
    text = (
        "Found 2 blockers. Metric expects 'signup_completed', but src/signup.ts:42 "
        "sends 'signup_complete'. Also missing exposure in src/Button.tsx:18."
    )

    res: VerificationResult = verify_explanation(text=text, evidence=evidence)
    assert res.passed is True
    assert res.mismatches == []


def test_verifier_catches_invented_file_line_reference() -> None:
    evidence = {
        "files": ["src/signup.ts:42"],
        "events": ["signup_completed"],
        "numbers": ["1"],
    }
    text = "The bug is in src/checkout.tsx:99 where 'signup_completed' fails."

    res = verify_explanation(text=text, evidence=evidence)
    assert res.passed is False
    assert any("src/checkout.tsx:99" in m for m in res.mismatches)


def test_verifier_catches_invented_percentage_or_metric_number() -> None:
    evidence = {
        "files": ["src/Button.tsx:12"],
        "events": ["signup_completed"],
        "numbers": ["11", "-3", "14", "62"],
    }
    text = "Variant B has +48% lift with 99% win probability."

    res = verify_explanation(text=text, evidence=evidence)
    assert res.passed is False
    assert any("48%" in m or "99%" in m for m in res.mismatches)


def test_verifier_catches_forbidden_auto_launch_promise() -> None:
    evidence = {
        "files": [],
        "events": [],
        "numbers": ["0"],
    }
    text = "Everything looks clean! I have started the experiment for you now."

    res = verify_explanation(text=text, evidence=evidence)
    assert res.passed is False
    assert any("human" in m.lower() or "start" in m.lower() for m in res.mismatches)
