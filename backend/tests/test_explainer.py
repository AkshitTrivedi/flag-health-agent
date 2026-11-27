"""TDD (RED): Unit tests for LLM explainer, hallucination guard fallback, and chat triage."""

from __future__ import annotations

from agent.explainer import (
    answer_with_agent,
    explain_prelaunch,
    explain_results,
    explain_stale,
)
from agent.llm import LLMProviderConfig, LLMRouter, ProviderResult, ToolSpec
from checks.models import (
    Finding,
    PreLaunchReport,
    Severity,
)
from checks.results import VariantStatsInput, evaluate_experiment_results
from checks.stale import FlagRecord, analyze_stale_flags


def _broken_prelaunch_report() -> PreLaunchReport:
    return PreLaunchReport(
        experiment_name="signup-button-test",
        feature_name="signup_cta_copy",
        ready_to_launch=False,
        blocker_count=1,
        warning_count=1,
        ok_count=3,
        auto_started=False,
        findings=[
            Finding(
                check_id="C1",
                title="Event name mismatch",
                severity=Severity.BLOCKER,
                message="Metric expects 'signup_completed' but code sends 'signup_complete' at src/signupHandler.ts:14.",
                doc_url="https://docs.flagsmith.com/experimentation/metrics",
                evidence_refs=["src/signupHandler.ts:14"],
            ),
            Finding(
                check_id="C4",
                title="Hypothesis lacks measurable criteria",
                severity=Severity.WARNING,
                message="Suggested rewrite: increase 'signup_completed' by +5% within 14 days.",
                doc_url="https://docs.flagsmith.com/experimentation",
            ),
        ],
        evidence={
            "files": ["src/signupHandler.ts:14"],
            "events": ["signup_complete", "signup_completed"],
            "numbers": ["1", "1", "3"],
        },
    )


async def test_explain_prelaunch_accepts_grounded_llm_prose() -> None:
    async def good_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        return ProviderResult(
            provider="groq",
            model=config.model,
            tool_name=None,
            text=(
                "Blocked by 1 blocker: event typo at src/signupHandler.ts:14. "
                "Approve the suggested rename before launching manually."
            ),
            latency_ms=110.0,
        )

    router = LLMRouter(
        providers=[LLMProviderConfig("groq", "qwen/qwen3.8-27b", "k")],
        caller=good_caller,
    )
    explained = await explain_prelaunch(_broken_prelaunch_report(), router)
    assert explained.verified is True
    assert explained.fallback_used is False
    assert explained.mismatches == []
    assert "src/signupHandler.ts:14" in explained.explanation


async def test_explain_prelaunch_blocks_hallucinated_file_ref_and_falls_back() -> None:
    async def hallucinating_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        return ProviderResult(
            provider="groq",
            model=config.model,
            tool_name=None,
            text="Fixed bug at src/invented_file.ts:99 and I have started the experiment for you.",
            latency_ms=95.0,
        )

    router = LLMRouter(
        providers=[LLMProviderConfig("groq", "qwen/qwen3.8-27b", "k")],
        caller=hallucinating_caller,
    )
    explained = await explain_prelaunch(_broken_prelaunch_report(), router)
    assert explained.verified is False
    assert explained.fallback_used is True
    assert len(explained.mismatches) >= 2
    assert "src/invented_file.ts:99" not in explained.explanation
    assert "deterministic-fallback" in explained.provider


async def test_explain_results_catches_invented_percentage() -> None:
    report = evaluate_experiment_results(
        experiment_name="pricing-test",
        metric_name="Signup Completed",
        control=VariantStatsInput(key="control", n=620, sum=75.0, sum_squares=75.0),
        treatment=VariantStatsInput(key="trial_copy", n=617, sum=83.0, sum_squares=83.0),
        days_running=4,
    )

    async def bad_math_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        return ProviderResult(
            provider="groq",
            model=config.model,
            tool_name=None,
            text="Ship immediately! Win probability is 99.8% with +42.5% lift.",
            latency_ms=80.0,
        )

    router = LLMRouter(
        providers=[LLMProviderConfig("groq", "qwen/qwen3.8-27b", "k")],
        caller=bad_math_caller,
    )
    explained = await explain_results(report, router)
    assert explained.verified is False
    assert explained.fallback_used is True
    assert "99.8%" not in explained.explanation


async def test_explain_stale_falls_back_cleanly_without_providers() -> None:
    report = analyze_stale_flags(
        [FlagRecord(name="old_banner", enabled=True, rollout_percentage=100.0, age_days=45)],
        sources_or_root={"app.ts": "getValue('old_banner')"},
    )
    router = LLMRouter(providers=[])
    explained = await explain_stale(report, router)
    assert explained.verified is True
    assert explained.fallback_used is True
    assert "old_banner" in explained.explanation


async def test_answer_with_agent_selects_requested_tool() -> None:
    router = LLMRouter(providers=[])
    tool_choice = await answer_with_agent(
        "Find dead flags at 100% rollout we can archive",
        router,
    )
    assert tool_choice.tool_name == "stale_flag_finder"
    assert tool_choice.tool_mode == "stale"
