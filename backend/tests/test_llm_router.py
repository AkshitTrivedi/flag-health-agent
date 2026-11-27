"""TDD (RED): Unit tests for the unified LLM Router and deterministic fallback."""

from __future__ import annotations

import pytest

from agent.llm import (
    LLMProviderConfig,
    LLMRouter,
    ProviderResult,
    ToolSpec,
)


def _sample_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="prelaunch_checker",
            description="Check a Flagsmith experiment setup and app code before launch.",
            parameters={
                "type": "object",
                "properties": {
                    "experiment_name": {"type": "string"},
                },
                "required": ["experiment_name"],
            },
        ),
        ToolSpec(
            name="results_reader",
            description="Read post-launch experiment results and Bayesian statistics.",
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
            description="Find stale or 100% rolled out flags that can be cleaned up.",
            parameters={
                "type": "object",
                "properties": {},
            },
        ),
    ]


async def test_router_uses_primary_provider_when_healthy() -> None:
    calls: list[str] = []

    async def fake_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        calls.append(config.provider)
        return ProviderResult(
            provider=config.provider,
            model=config.model,
            tool_name="prelaunch_checker",
            tool_args={"experiment_name": "signup-button-test"},
            text="",
            latency_ms=42.0,
        )

    router = LLMRouter(
        providers=[
            LLMProviderConfig(provider="gemini", model="gemini-2.5-flash", api_key="g-key"),
            LLMProviderConfig(provider="groq", model="llama-3.3-70b-versatile", api_key="q-key"),
        ],
        caller=fake_caller,
    )

    result = await router.route(
        messages=[{"role": "user", "content": "Check my signup-button-test experiment"}],
        tools=_sample_tools(),
    )

    assert calls == ["gemini"]
    assert result.provider == "gemini"
    assert result.tool_name == "prelaunch_checker"
    assert result.tool_args == {"experiment_name": "signup-button-test"}
    assert result.fallback_used is False
    assert result.errors == []


async def test_router_falls_back_when_primary_errors_or_rate_limits() -> None:
    calls: list[str] = []

    async def fake_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        calls.append(config.provider)
        if config.provider == "gemini":
            raise RuntimeError("429 Resource Exhausted")
        return ProviderResult(
            provider=config.provider,
            model=config.model,
            tool_name="results_reader",
            tool_args={"experiment_name": "signup-button-test"},
            text="",
            latency_ms=85.0,
        )

    router = LLMRouter(
        providers=[
            LLMProviderConfig(provider="gemini", model="gemini-2.5-flash", api_key="g-key"),
            LLMProviderConfig(provider="groq", model="llama-3.3-70b-versatile", api_key="q-key"),
        ],
        caller=fake_caller,
    )

    result = await router.route(
        messages=[{"role": "user", "content": "How are my results for signup-button-test?"}],
        tools=_sample_tools(),
    )

    assert calls == ["gemini", "groq"]
    assert result.provider == "groq"
    assert result.tool_name == "results_reader"
    assert result.fallback_used is True
    assert len(result.errors) == 1
    assert "429" in result.errors[0]


async def test_router_uses_deterministic_fallback_when_all_providers_fail() -> None:
    async def failing_caller(
        config: LLMProviderConfig,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> ProviderResult:
        raise TimeoutError(f"{config.provider} timed out")

    router = LLMRouter(
        providers=[
            LLMProviderConfig(provider="gemini", model="gemini-2.5-flash", api_key="g-key"),
            LLMProviderConfig(provider="groq", model="llama-3.3-70b-versatile", api_key="q-key"),
        ],
        caller=failing_caller,
    )

    result = await router.route(
        messages=[{"role": "user", "content": "Find any stale flags we can clean up"}],
        tools=_sample_tools(),
    )

    assert result.provider == "deterministic-fallback"
    assert result.tool_name == "stale_flag_finder"
    assert result.fallback_used is True
    assert len(result.errors) == 2


async def test_router_skips_providers_with_empty_keys_and_respects_priority() -> None:
    env = {
        "GEMINI_API_KEY": "",
        "GROQ_API_KEY": "  ",
        "MISTRAL_API_KEY": "m-key",
        "NVIDIA_API_KEY": "n-key",
    }
    configs = LLMRouter.discover_providers(env=env, preferred_order=["gemini", "groq", "nvidia", "mistral"])
    assert [c.provider for c in configs] == ["nvidia", "mistral"]


@pytest.mark.parametrize(
    ("prompt", "expected_tool"),
    [
        ("Check my experiment before launch", "prelaunch_checker"),
        ("Why is signup-button-test still collecting data?", "prelaunch_checker"),
        ("How are the results and win probability for pricing-test?", "results_reader"),
        ("Is it safe to ship based on Bayesian lift?", "results_reader"),
        ("Find stale dead flags at 100% rollout to archive", "stale_flag_finder"),
    ],
)
async def test_deterministic_fallback_routes_all_three_tools_accurately(
    prompt: str, expected_tool: str
) -> None:
    router = LLMRouter(providers=[])
    result = await router.route(
        messages=[{"role": "user", "content": prompt}],
        tools=_sample_tools(),
    )
    assert result.provider == "deterministic-fallback"
    assert result.tool_name == expected_tool
