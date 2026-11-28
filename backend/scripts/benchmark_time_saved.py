"""Reproducible time-saved benchmark across all 6 Flag Health Agent lifecycle scenes."""

from __future__ import annotations

import asyncio
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv

from api_routes import (
    CheckRequest,
    ResultsRequest,
    StaleRequest,
    _build_router,
    _load_fixture_bundle,
    _run_prelaunch,
    _run_results,
    _run_stale,
    _scan_scene_code,
)
from checks.models import ExperimentConfig
from checks.prelaunch import run_prelaunch_checks
from checks.results import evaluate_from_flagsmith_payload
from checks.stale import FlagRecord, analyze_stale_flags

# Baseline manual engineering audit estimates (minutes per check across Flagsmith UI + codebase grep + stats):
# C1-C8 pre-launch cross-check across Flagsmith dashboard + repo files + hypothesis review: ~10 min (600s)
# R1-R5 post-launch inference + manual chi-squared SRM verification + peeking check: ~8 min (480s)
# Stale flag audit across project flags + repo reference search + active experiment check: ~12 min (720s)
MANUAL_ESTIMATE_SECONDS = {
    "broken-signup": 600.0,
    "identity-drift": 600.0,
    "clean-ready": 480.0,
    "results-inconclusive": 480.0,
    "results-srm": 480.0,
    "stale-flags": 720.0,
}


def benchmark_deterministic_rules(runs: int = 10) -> dict[str, list[float]]:
    bundle = _load_fixture_bundle()
    scenes = bundle["scenes"]
    timings: dict[str, list[float]] = {k: [] for k in MANUAL_ESTIMATE_SECONDS}

    for _ in range(runs):
        for sid in ("broken-signup", "identity-drift", "clean-ready"):
            scene = scenes[sid]
            t0 = time.perf_counter()
            scan, _ = _scan_scene_code(scene["code_path"])
            exp = ExperimentConfig.model_validate(scene["experiment"])
            run_prelaunch_checks(exp, scan)
            timings[sid].append((time.perf_counter() - t0) * 1000.0)

        for sid in ("results-inconclusive", "results-srm"):
            scene = scenes[sid]
            t0 = time.perf_counter()
            exp_payload = {
                "name": scene["experiment_name"],
                "expected_shares": scene["expected_shares"],
                "metrics": scene["results"]["payload"]["metrics"],
            }
            evaluate_from_flagsmith_payload(
                exp_payload,
                {"results": scene["results"]},
                days_running=int(scene.get("days_running", 7)),
            )
            timings[sid].append((time.perf_counter() - t0) * 1000.0)

        stale_scene = scenes["stale-flags"]
        t0 = time.perf_counter()
        _, target = _scan_scene_code(stale_scene["code_path"])
        flags = [FlagRecord.model_validate(f) for f in stale_scene["features"]]
        analyze_stale_flags(flags, target)
        timings["stale-flags"].append((time.perf_counter() - t0) * 1000.0)

    return timings


async def benchmark_full_end_to_end() -> dict[str, tuple[float, str, bool]]:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    router = _build_router()
    results: dict[str, tuple[float, str, bool]] = {}

    for sid in ("broken-signup", "identity-drift", "clean-ready"):
        t0 = time.perf_counter()
        res = await _run_prelaunch(CheckRequest(scene_id=sid), router)
        results[sid] = (
            (time.perf_counter() - t0) * 1000.0,
            res.llm_meta.provider,
            res.llm_meta.verified,
        )

    for sid in ("results-inconclusive", "results-srm"):
        t0 = time.perf_counter()
        res = await _run_results(ResultsRequest(scene_id=sid), router)
        results[sid] = (
            (time.perf_counter() - t0) * 1000.0,
            res.llm_meta.provider,
            res.llm_meta.verified,
        )

    t0 = time.perf_counter()
    res = await _run_stale(StaleRequest(scene_id="stale-flags"), router)
    results["stale-flags"] = (
        (time.perf_counter() - t0) * 1000.0,
        res.llm_meta.provider,
        res.llm_meta.verified,
    )
    return results


async def main() -> None:
    runs = 10
    det = benchmark_deterministic_rules(runs=runs)
    e2e = await benchmark_full_end_to_end()

    print(f"Benchmark across {runs} deterministic runs + 1 live LLM-verified pass per scene:\n")
    print(
        f"{'Scene':<22} {'Rule Median ms':<16} {'End-to-End ms':<15} "
        f"{'Manual Est':<12} {'Provider (Verified)'}"
    )
    print("-" * 88)

    total_e2e_s = 0.0
    total_manual_s = 0.0
    for sid, lats in det.items():
        med_ms = statistics.median(lats)
        e2e_ms, provider, verified = e2e[sid]
        man_s = MANUAL_ESTIMATE_SECONDS[sid]
        total_e2e_s += e2e_ms / 1000.0
        total_manual_s += man_s
        print(
            f"{sid:<22} {med_ms:<16.2f} {e2e_ms:<15.1f} "
            f"{man_s/60:<11.0f}m {provider} (verified={verified})"
        )

    print("-" * 88)
    print(
        f"Total across all 6 audits: Agent = {total_e2e_s:.2f}s vs "
        f"Manual checklist = {total_manual_s/60:.0f}m ({total_manual_s/total_e2e_s:,.0f}x faster)"
    )


if __name__ == "__main__":
    asyncio.run(main())
