"""Benchmark all configured free LLM providers in backend/.env on real tool-calling tasks."""

from __future__ import annotations

import asyncio
from pathlib import Path

from dotenv import load_dotenv

from agent.llm import LLMRouter, ToolSpec, default_provider_caller

BENCHMARK_TOOLS = [
    ToolSpec(
        name="prelaunch_checker",
        description="Inspect a Flagsmith experiment setup and application source code before launch.",
        parameters={
            "type": "object",
            "properties": {
                "experiment_name": {
                    "type": "string",
                    "description": "The experiment or feature name to verify.",
                }
            },
            "required": ["experiment_name"],
        },
    ),
    ToolSpec(
        name="results_reader",
        description="Read post-launch experiment results, win probability, credible intervals, and SRM checks.",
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
        description="Scan Flagsmith flags and source code to find stale 100%-rolled-out or unused flags.",
        parameters={
            "type": "object",
            "properties": {},
        },
    ),
]

BENCHMARK_CASES = [
    (
        "Check my signup-button-test experiment setup before I launch it.",
        "prelaunch_checker",
    ),
    (
        "My pricing-banner test ran for 7 days. Can you check the Bayesian results and tell me if it's safe to ship?",
        "results_reader",
    ),
    (
        "Find any stale flags that have been at 100% rollout and can be archived.",
        "stale_flag_finder",
    ),
]


async def main() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(env_path)

    providers = LLMRouter.discover_providers()
    if not providers:
        print(f"No LLM API keys found in {env_path}. Copy .env.example to backend/.env first.")
        return

    print(f"Found {len(providers)} configured provider(s): {[p.provider for p in providers]}\n")
    print(f"{'Provider':<14} {'Model':<42} {'Score':<7} {'Avg ms':<9} Status")
    print("-" * 92)

    for cfg in providers:
        passed = 0
        latencies: list[float] = []
        last_err = ""
        for prompt, expected_tool in BENCHMARK_CASES:
            try:
                res = await asyncio.wait_for(
                    default_provider_caller(
                        cfg,
                        [
                            {
                                "role": "system",
                                "content": "You are Flag Health Agent. Select the single best tool for the user's request.",
                            },
                            {"role": "user", "content": prompt},
                        ],
                        BENCHMARK_TOOLS,
                    ),
                    timeout=15.0,
                )
                latencies.append(res.latency_ms)
                if res.tool_name == expected_tool:
                    passed += 1
                else:
                    last_err = f"picked {res.tool_name!r} instead of {expected_tool!r}"
            except Exception as exc:  # noqa: BLE001
                msg = (str(exc).strip() or type(exc).__name__).splitlines()[0]
                last_err = msg[:60]

        avg_ms = f"{sum(latencies)/len(latencies):.0f}" if latencies else "-"
        status = "PASS" if passed == len(BENCHMARK_CASES) else (last_err or "PARTIAL")
        print(
            f"{cfg.provider:<14} {cfg.model:<42} {passed}/{len(BENCHMARK_CASES):<5} "
            f"{avg_ms:<9} {status}",
            flush=True,
        )


if __name__ == "__main__":
    asyncio.run(main())
