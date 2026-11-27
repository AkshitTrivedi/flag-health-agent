"""Unified LLM Router with tool calling, multi-provider failover, and deterministic fallback."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from google import genai
from google.genai import types as genai_types
from openai import AsyncOpenAI


@dataclass(frozen=True)
class ToolSpec:
    """Provider-agnostic tool/function schema exposed to LLMs."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ProviderSpec:
    """Static registry metadata for an LLM provider."""

    provider: str
    env_var: str
    default_model: str
    base_url: str | None = None


PROVIDER_SPECS: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        provider="gemini",
        env_var="GEMINI_API_KEY",
        default_model="gemini-3.1-flash-lite",
    ),
    "groq": ProviderSpec(
        provider="groq",
        env_var="GROQ_API_KEY",
        default_model="qwen/qwen3.8-27b",
        base_url="https://api.groq.com/openai/v1",
    ),
    "nvidia": ProviderSpec(
        provider="nvidia",
        env_var="NVIDIA_API_KEY",
        default_model="nvidia/nemotron-3.5-lightning-30b-a3b",
        base_url="https://integrate.api.nvidia.com/v1",
    ),
    "mistral": ProviderSpec(
        provider="mistral",
        env_var="MISTRAL_API_KEY",
        default_model="mistral-small-latest",
        base_url="https://api.mistral.ai/v1",
    ),
    "openrouter": ProviderSpec(
        provider="openrouter",
        env_var="OPENROUTER_API_KEY",
        default_model="nvidia/nemotron-3.5-lightning:free",
        base_url="https://openrouter.ai/api/v1",
    ),
    "huggingface": ProviderSpec(
        provider="huggingface",
        env_var="HF_TOKEN",
        default_model="Qwen/Qwen2.5-72B-Instruct",
        base_url="https://router.huggingface.co/v1",
    ),
    "llama_cloud": ProviderSpec(
        provider="llama_cloud",
        env_var="LLAMA_CLOUD_API_KEY",
        default_model="Llama-3.3-70B-Instruct",
        base_url="https://api.llama.com/compat/v1/",
    ),
}

DEFAULT_PROVIDER_ORDER: tuple[str, ...] = (
    "groq",
    "gemini",
    "nvidia",
    "openrouter",
    "mistral",
    "huggingface",
    "llama_cloud",
)


@dataclass(frozen=True)
class LLMProviderConfig:
    """Runtime configuration for a single enabled provider."""

    provider: str
    model: str
    api_key: str
    base_url: str | None = None
    timeout_seconds: float = 20.0


@dataclass(frozen=True)
class ProviderResult:
    """Normalized result returned by a single LLM provider invocation."""

    provider: str
    model: str
    tool_name: str | None
    tool_args: dict[str, Any] = field(default_factory=dict)
    text: str = ""
    latency_ms: float = 0.0


@dataclass(frozen=True)
class RoutedResponse:
    """Final routed response including failover metadata."""

    provider: str
    model: str
    tool_name: str | None
    tool_args: dict[str, Any] = field(default_factory=dict)
    text: str = ""
    latency_ms: float = 0.0
    fallback_used: bool = False
    errors: list[str] = field(default_factory=list)


CallerFn = Callable[
    [LLMProviderConfig, list[dict[str, str]], list[ToolSpec]],
    Awaitable[ProviderResult],
]


def _extract_experiment_name(text: str) -> str:
    quoted = re.search(r'["\']([a-zA-Z0-9_-]{3,})["\']', text)
    if quoted:
        return quoted.group(1)
    hyphenated = re.search(r"\b([a-z0-9]+(?:-[a-z0-9]+)+)\b", text.lower())
    if hyphenated:
        return hyphenated.group(1)
    return ""


def _deterministic_route(
    messages: Sequence[dict[str, str]],
    tools: Sequence[ToolSpec],
) -> ProviderResult:
    """Rule-based fallback when no LLM provider is available or all fail."""
    last_user = next(
        (m.get("content", "") for m in reversed(messages) if m.get("role") == "user"),
        "",
    )
    lower = last_user.lower()
    available = {t.name for t in tools}
    experiment_name = _extract_experiment_name(last_user)

    stale_keywords = ("stale", "clean up", "cleanup", "dead flag", "archive", "unused", "100%")
    results_keywords = (
        "result",
        "win probability",
        "credible interval",
        "bayesian",
        "lift",
        "srm",
        "safe to ship",
        "ship it",
        "inconclusive",
    )

    chosen: str | None = None
    args: dict[str, Any] = {}
    if any(k in lower for k in stale_keywords) and "stale_flag_finder" in available:
        chosen = "stale_flag_finder"
    elif any(k in lower for k in results_keywords) and "results_reader" in available:
        chosen = "results_reader"
        if experiment_name:
            args["experiment_name"] = experiment_name
    elif "prelaunch_checker" in available:
        chosen = "prelaunch_checker"
        if experiment_name:
            args["experiment_name"] = experiment_name
    elif tools:
        chosen = tools[0].name

    return ProviderResult(
        provider="deterministic-fallback",
        model="rules-v1",
        tool_name=chosen,
        tool_args=args,
        text="Routed via deterministic rule fallback (no live LLM response used).",
        latency_ms=0.0,
    )


async def _call_gemini(
    config: LLMProviderConfig,
    messages: list[dict[str, str]],
    tools: list[ToolSpec],
) -> ProviderResult:
    start = time.perf_counter()
    client = genai.Client(api_key=config.api_key)

    declarations = [
        genai_types.FunctionDeclaration(
            name=t.name,
            description=t.description,
            parameters_json_schema=t.parameters,
        )
        for t in tools
    ]
    system_parts = [m["content"] for m in messages if m.get("role") == "system"]
    contents = [
        genai_types.Content(
            role="model" if m.get("role") == "assistant" else "user",
            parts=[genai_types.Part.from_text(text=m.get("content", ""))],
        )
        for m in messages
        if m.get("role") != "system"
    ]

    gen_config = genai_types.GenerateContentConfig(
        temperature=0.0,
        system_instruction="\n".join(system_parts) if system_parts else None,
        tools=[genai_types.Tool(function_declarations=declarations)] if declarations else None,
    )
    response = await client.aio.models.generate_content(
        model=config.model,
        contents=contents,
        config=gen_config,
    )
    latency_ms = (time.perf_counter() - start) * 1000.0

    tool_name: str | None = None
    tool_args: dict[str, Any] = {}
    if response.function_calls:
        first_call = response.function_calls[0]
        tool_name = first_call.name
        tool_args = dict(first_call.args or {})

    return ProviderResult(
        provider=config.provider,
        model=config.model,
        tool_name=tool_name,
        tool_args=tool_args,
        text=(response.text or "") if not tool_name else "",
        latency_ms=round(latency_ms, 1),
    )


async def _call_openai_compat(
    config: LLMProviderConfig,
    messages: list[dict[str, str]],
    tools: list[ToolSpec],
) -> ProviderResult:
    start = time.perf_counter()
    client = AsyncOpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=config.timeout_seconds,
    )
    openai_tools = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            },
        }
        for t in tools
    ]
    kwargs: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.0,
    }
    if openai_tools:
        kwargs["tools"] = openai_tools
        kwargs["tool_choice"] = "auto"

    response = await client.chat.completions.create(**kwargs)
    latency_ms = (time.perf_counter() - start) * 1000.0

    choice = response.choices[0].message
    tool_name: str | None = None
    tool_args: dict[str, Any] = {}
    if choice.tool_calls:
        tc = choice.tool_calls[0]
        tool_name = tc.function.name
        raw_args = tc.function.arguments or "{}"
        tool_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)

    return ProviderResult(
        provider=config.provider,
        model=config.model,
        tool_name=tool_name,
        tool_args=tool_args,
        text=choice.content or "",
        latency_ms=round(latency_ms, 1),
    )


async def default_provider_caller(
    config: LLMProviderConfig,
    messages: list[dict[str, str]],
    tools: list[ToolSpec],
) -> ProviderResult:
    """Dispatch a provider call to either Gemini native SDK or OpenAI-compatible API."""
    if config.provider == "gemini":
        return await _call_gemini(config, messages, tools)
    return await _call_openai_compat(config, messages, tools)


class LLMRouter:
    """Routes prompts through ordered LLM providers with automatic failover."""

    def __init__(
        self,
        providers: Sequence[LLMProviderConfig] | None = None,
        caller: CallerFn | None = None,
    ) -> None:
        self.providers = (
            list(providers) if providers is not None else self.discover_providers()
        )
        self._caller = caller or default_provider_caller

    @staticmethod
    def discover_providers(
        env: Mapping[str, str] | None = None,
        preferred_order: Sequence[str] | None = None,
        model_overrides: Mapping[str, str] | None = None,
    ) -> list[LLMProviderConfig]:
        """Build ordered provider configs for every non-empty API key in env."""
        source = env if env is not None else os.environ
        order = list(preferred_order or DEFAULT_PROVIDER_ORDER)
        overrides = model_overrides or {}

        configs: list[LLMProviderConfig] = []
        for name in order:
            spec = PROVIDER_SPECS.get(name)
            if not spec:
                continue
            key = source.get(spec.env_var, "").strip()
            if not key:
                continue
            configs.append(
                LLMProviderConfig(
                    provider=spec.provider,
                    model=overrides.get(name, spec.default_model),
                    api_key=key,
                    base_url=spec.base_url,
                )
            )
        return configs

    async def route(
        self,
        messages: list[dict[str, str]],
        tools: list[ToolSpec],
    ) -> RoutedResponse:
        """Try configured providers in priority order, falling back cleanly on error."""
        errors: list[str] = []
        for idx, config in enumerate(self.providers):
            try:
                res = await asyncio.wait_for(
                    self._caller(config, messages, tools),
                    timeout=config.timeout_seconds,
                )
                return RoutedResponse(
                    provider=res.provider,
                    model=res.model,
                    tool_name=res.tool_name,
                    tool_args=res.tool_args,
                    text=res.text,
                    latency_ms=res.latency_ms,
                    fallback_used=idx > 0,
                    errors=errors,
                )
            except Exception as exc:  # noqa: BLE001 - intentional provider isolation
                detail = str(exc).strip() or type(exc).__name__
                errors.append(f"{config.provider} ({config.model}): {detail}")

        fallback = _deterministic_route(messages, tools)
        return RoutedResponse(
            provider=fallback.provider,
            model=fallback.model,
            tool_name=fallback.tool_name,
            tool_args=fallback.tool_args,
            text=fallback.text,
            latency_ms=fallback.latency_ms,
            fallback_used=True,
            errors=errors,
        )

    async def generate_text(
        self,
        messages: list[dict[str, str]],
        fallback_text: str = "",
    ) -> RoutedResponse:
        """Request plain-text explanation across providers with deterministic fallback."""
        errors: list[str] = []
        for idx, config in enumerate(self.providers):
            try:
                res = await asyncio.wait_for(
                    self._caller(config, messages, []),
                    timeout=config.timeout_seconds,
                )
                if res.text.strip():
                    return RoutedResponse(
                        provider=res.provider,
                        model=res.model,
                        tool_name=None,
                        text=res.text.strip(),
                        latency_ms=res.latency_ms,
                        fallback_used=idx > 0,
                        errors=errors,
                    )
                errors.append(f"{config.provider} ({config.model}): empty response")
            except Exception as exc:  # noqa: BLE001 - intentional provider isolation
                detail = str(exc).strip() or type(exc).__name__
                errors.append(f"{config.provider} ({config.model}): {detail}")

        return RoutedResponse(
            provider="deterministic-fallback",
            model="template-v1",
            tool_name=None,
            text=fallback_text,
            latency_ms=0.0,
            fallback_used=True,
            errors=errors,
        )
