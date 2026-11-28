"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ExternalLink,
  Flag,
  Maximize2,
  Minimize2,
  Play,
  SearchCheck,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const TOTAL_SLIDES = 7;

export function PresentationDeck() {
  const [index, setIndex] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const goTo = useCallback((target: number) => {
    setIndex(Math.max(0, Math.min(TOTAL_SLIDES - 1, target)));
  }, []);

  const toggleFullscreen = useCallback(() => {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      void document.exitFullscreen?.().catch(() => {});
    }
  }, []);

  useEffect(() => {
    const onFullscreenChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) {
        return;
      }
      if (event.key === "ArrowRight" || event.key === " " || event.key === "PageDown") {
        event.preventDefault();
        goTo(index + 1);
      } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
        event.preventDefault();
        goTo(index - 1);
      } else if (event.key === "Home") {
        event.preventDefault();
        goTo(0);
      } else if (event.key === "End") {
        event.preventDefault();
        goTo(TOTAL_SLIDES - 1);
      } else if (event.key.toLowerCase() === "f") {
        event.preventDefault();
        toggleFullscreen();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("fullscreenchange", onFullscreenChange);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("fullscreenchange", onFullscreenChange);
    };
  }, [index, goTo, toggleFullscreen]);

  return (
    <div className="relative flex min-h-screen flex-col justify-between bg-zinc-950 text-zinc-100 selection:bg-indigo-500/30">
      {/* Subtle radial glow matching Incident Detective pitch theme & main dashboard */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 bg-[radial-gradient(900px_420px_at_85%_0%,rgba(99,102,241,0.14),transparent_70%)]"
      />

      {/* Top HUD */}
      <header className="relative z-10 flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800/80 px-6 py-3.5 md:px-12">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-indigo-500/40 bg-indigo-500/15 text-indigo-300">
            <Flag className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-white">
            Flag Health Agent
          </span>
          <Badge variant="info">Toggle Wars · Track 02</Badge>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={toggleFullscreen}
            title="Press F for Fullscreen"
            className="text-zinc-300"
          >
            {isFullscreen ? (
              <Minimize2 className="h-3.5 w-3.5" />
            ) : (
              <Maximize2 className="h-3.5 w-3.5" />
            )}
            <span className="hidden sm:inline">Fullscreen (F)</span>
          </Button>
          <Link
            href="/"
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-3 text-xs font-semibold text-emerald-200 transition-colors hover:bg-emerald-500/25"
          >
            <Play className="h-3.5 w-3.5" />
            Live App
          </Link>
        </div>
      </header>

      {/* Main Slide Canvas */}
      <main className="relative z-10 mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-6 py-8 md:px-12">
        {index === 0 && (
          <section className="grid items-center gap-10 lg:grid-cols-[1.1fr_0.9fr]">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
                Toggle Wars · Track 02 · AI Agents & Feature Flags
              </p>
              <h1 className="mt-4 text-4xl font-bold tracking-tight text-white sm:text-6xl">
                Flag Health <span className="text-indigo-400">Agent</span>
              </h1>
              <p className="mt-5 max-w-xl text-lg leading-relaxed text-zinc-200 sm:text-xl">
                An AI lifecycle auditor for Flagsmith feature flags and A/B experiments.
              </p>
              <div className="mt-6 rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-5 py-3.5 text-base font-semibold text-indigo-200">
                The model explains. Code decides. A human acts.
              </div>
              <div className="mt-6 flex flex-wrap gap-2 text-xs text-zinc-300">
                <Badge variant="neutral">Pre-launch (C1–C8)</Badge>
                <Badge variant="neutral">Bayesian &amp; SRM (R1–R5)</Badge>
                <Badge variant="neutral">Stale Flag Finder</Badge>
                <Badge variant="ok">Human [Approve] Gate</Badge>
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/75 p-5 shadow-2xl">
              <svg
                viewBox="0 0 460 390"
                className="w-full"
                role="img"
                aria-label="Flag Health Agent pipeline from Flagsmith API and code scan through deterministic checks and LLM verifier to human Approve gate"
              >
                <rect x="30" y="18" width="185" height="62" rx="12" fill="#18181b" stroke="#6366f1" strokeWidth="1.5" />
                <text x="122" y="45" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">Flagsmith API / MCP</text>
                <text x="122" y="64" textAnchor="middle" fill="#a1a1aa" fontSize="11">Metrics · Variants · Results</text>

                <rect x="245" y="18" width="185" height="62" rx="12" fill="#18181b" stroke="#6366f1" strokeWidth="1.5" />
                <text x="337" y="45" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">App Code Scanner</text>
                <text x="337" y="64" textAnchor="middle" fill="#a1a1aa" fontSize="11">Python AST · JS/TS SDK</text>

                <path d="M122 80 L195 128" stroke="#6366f1" strokeWidth="2" fill="none" />
                <path d="M337 80 L265 128" stroke="#6366f1" strokeWidth="2" fill="none" />

                <rect x="65" y="128" width="330" height="68" rx="12" fill="#1e1b4b" stroke="#818cf8" strokeWidth="2" />
                <text x="230" y="156" textAnchor="middle" fill="#ffffff" fontSize="15" fontWeight="700">Deterministic Python Engine</text>
                <text x="230" y="177" textAnchor="middle" fill="#c7d2fe" fontSize="12">C1–C8 Rules · Bayesian Delta Method · Chi² SRM</text>

                <path d="M230 196 L230 226" stroke="#818cf8" strokeWidth="2" fill="none" />

                <rect x="65" y="226" width="330" height="60" rx="12" fill="#18181b" stroke="#f59e0b" strokeWidth="1.5" />
                <text x="230" y="252" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">LLM Explainer + Hallucination Verifier</text>
                <text x="230" y="271" textAnchor="middle" fill="#fcd34d" fontSize="11">Checks every file:line, %, and blocks auto-launch claims</text>

                <path d="M230 286 L230 314" stroke="#10b981" strokeWidth="2" fill="none" />

                <rect x="65" y="314" width="330" height="60" rx="12" fill="#064e3b" stroke="#10b981" strokeWidth="2" />
                <text x="230" y="340" textAnchor="middle" fill="#ffffff" fontSize="15" fontWeight="700">Human Clicks [Approve]</text>
                <text x="230" y="359" textAnchor="middle" fill="#6ee7b7" fontSize="11">Unified Diff Preview · Audit Log · auto_started: false</text>
              </svg>
            </div>
          </section>
        )}

        {index === 1 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              The Problem
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Three days later: <span className="text-rose-400">still collecting data.</span>
            </h2>
            <p className="mt-4 max-w-3xl text-lg text-zinc-300">
              Priya launches a 50/50 CTA experiment (<code className="rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-indigo-200">signup-button-test</code>). Nothing crashes — no 500s, no exceptions — yet zero conversions arrive. An ended Flagsmith experiment cannot be restarted.
            </p>

            <div className="mt-8 grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">C1 BLOCKER</Badge>
                  <code className="font-mono text-xs text-rose-200">src/signupHandler.ts:9</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Case-Sensitive Event Typo</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  Flagsmith metric expects <code>signup_completed</code>, but code sends <code>signup_complete</code>. Every conversion is silently dropped.
                </p>
              </div>

              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">C2 BLOCKER</Badge>
                  <code className="font-mono text-xs text-rose-200">src/SignupButton.tsx:11</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Missing $flag_exposure</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  UI reads <code>flagsmith.getValue(&quot;signup_cta_copy&quot;)</code> instead of <code>useExperiment()</code> — zero exposures are recorded.
                </p>
              </div>

              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">C8 BLOCKER</Badge>
                  <code className="font-mono text-xs text-rose-200">src/initFlagsmith.ts:6</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Event Pipeline Disabled</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  SDK initialized with <code>enableEvents: false</code>, silently discarding exposure and metric telemetry.
                </p>
              </div>

              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="warning">C4 WARNING</Badge>
                  <span className="text-xs font-medium text-amber-200">Experiment Setup</span>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Unmeasurable Hypothesis</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  <code>&quot;improve signups&quot;</code> lacks target metric, magnitude (+%), and evaluation timeframe.
                </p>
              </div>
            </div>
          </section>
        )}

        {index === 2 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Architecture
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              One Agent, <span className="text-indigo-400">Three Lifecycle Tools</span>
            </h2>
            <p className="mt-3 max-w-3xl text-base text-zinc-300">
              The LLM chooses one fixed read tool and explains results in plain English. Pure Python code computes every verdict.
            </p>

            <div className="mt-8 grid gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-indigo-300">
                  <SearchCheck className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">Tool 1</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Pre-Launch Checker</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Verifies C1–C8 across Flagsmith API setups and Python AST / JS-TS SDK calls: event spelling, exposures, identity alignment, keys, numeric metric values, and <code>enableEvents</code>.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-emerald-300">
                  <BarChart3 className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">Tool 2</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Bayesian Results Reader</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Enforces R1–R5 guardrails: sample floors (&ge; 50/arm), 5%–95% win-probability threshold, 95% credible intervals crossing zero, chi-squared SRM checks, and 7-day peeking cautions.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-amber-300">
                  <Trash2 className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">Tool 3</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Stale Flag Finder</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Cross-references Flagsmith flag rollout % and age with codebase references to flag 100%-rolled-out or 0-ref dead toggles while protecting active experiments.
                </p>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-5 py-4 text-sm text-emerald-100">
              <span>
                <strong>Hallucination Verifier + Human Gate:</strong> Every model summary is validated against <code>evidence.files</code>, <code>evidence.numbers</code>, and auto-launch bans.
              </span>
              <Badge variant="ok" className="shrink-0">
                Zero Unverified Claims
              </Badge>
            </div>
          </section>
        )}

        {index === 3 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Why Flagsmith
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Built directly on <span className="text-indigo-400">Flagsmith&apos;s Open-Source Mechanics</span>
            </h2>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Nested Metric Hydration</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Resolves <code>MetricDefinitionV1.definition.event</code> from <code>/experiment-metrics/&#123;id&#125;/</code> — not just display names.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Exact MCP Safety Boundary</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Mirrors Flagsmith&apos;s own <code>api/experimentation/views.py</code>: reads/patches allowed, <code>start</code>/<code>launch</code>/<code>complete</code> return <code>PermissionError</code>.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Statistical Parity</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Matches Flagsmith&apos;s <code>stats.py</code> delta-method <code>VariantStats</code>, chi-squared <code>srm_p_value</code>, and 95% winner bar (PR #9134).
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Bug-Aware Guardrails</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Includes PR #8798 null-SRM handling and PR #9137 sequential peeking warning (3.9% → 13.4% false-winner inflation).
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">SDK Version Verified</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Audits Python <code>flagsmith==6.7.0</code> (<code>get_experiment_flag</code>, <code>track_event</code>) and JS/React <code>12.6.0</code> (<code>useExperiment</code>).
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Zero-Setup Judge Replay</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Ships with 6 Flagsmith-shaped replay scenes + custom pasted JSON/code mode so judging never stalls on missing keys.
                </p>
              </div>
            </div>
          </section>
        )}

        {index === 4 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Engineering & Stack
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Built with Strict TDD &amp; <span className="text-indigo-400">Multi-LLM Failover</span>
            </h2>

            <div className="mt-8 grid gap-5 md:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="ok">100+ Automated Checks</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Red → Green → Refactor</h3>
                <ul className="mt-3 space-y-2 text-sm text-zinc-300">
                  <li>• <strong>100</strong> pytest specs (unit, API, adversarial)</li>
                  <li>• <strong>Vitest + RTL</strong> UI &amp; Approval flow tests</li>
                  <li>• <strong>Playwright</strong> Chromium E2E + overflow guard</li>
                </ul>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="info">4 Benchmarked Providers</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Benchmarked Free Router</h3>
                <ul className="mt-3 space-y-2 text-xs text-zinc-300">
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <code>nvidia/nemotron-3.5-lightning</code></span>
                    <span className="shrink-0 font-mono text-zinc-400">761ms</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <code>groq/qwen3.8-27b</code></span>
                    <span className="shrink-0 font-mono text-zinc-400">1,164ms</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <code>openrouter/nemotron-3.5:free</code></span>
                    <span className="shrink-0 font-mono text-zinc-400">1,407ms</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <code>gemini-3.1-flash-lite</code></span>
                    <span className="shrink-0 font-mono text-zinc-400">1,604ms</span>
                  </li>
                </ul>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="neutral">Vercel Services Monorepo</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Production Architecture</h3>
                <ul className="mt-3 space-y-2 text-sm text-zinc-300">
                  <li>• <code>frontend/</code>: Next.js 16 + Tailwind v4</li>
                  <li>• <code>backend/</code>: FastAPI on Python 3.13</li>
                  <li>• <code>/svc/api/*</code> unified ingress + Dry-Run lock</li>
                </ul>
              </div>
            </div>
          </section>
        )}

        {index === 5 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Proof & Honest Limits
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Measured Numbers. <span className="text-emerald-400">Zero Guessing.</span>
            </h2>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">8.20s</p>
                <p className="mt-2 text-sm text-zinc-300">
                  6 live LLM-verified audits vs ~56 min manual (~410× faster)
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">100/100</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Pytest suite + Playwright E2E green after final edits
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-indigo-300">6/6</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Distinct scenes verified with <code>verified=True</code> prose
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">0</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Autonomous experiment launches (<code>auto_started: false</code>)
                </p>
              </div>
            </div>

            <div className="mt-6 rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-amber-200">
                Honest Boundaries (LIMITATIONS.md)
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-zinc-200">
                Static AST/regex scanning catches literal SDK strings (<code>trackEvent(&quot;...&quot;)</code>) rather than dynamic runtime variables; ephemeral serverless deployments enforce <code>APPROVE_DRY_RUN=true</code> so shared cloud bundles stay immutable.
              </p>
            </div>
          </section>
        )}

        {index === 6 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Live Walkthrough Ready
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Now let&apos;s run the <span className="text-emerald-400">Live App</span>
            </h2>
            <p className="mt-3 max-w-3xl text-base text-zinc-300">
              Four replay scenes covering pre-launch blockers, statistical guardrails, stale flags, and chat:
            </p>

            <div className="mt-6 grid gap-3 md:grid-cols-2">
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
                <div>
                  <p className="font-semibold text-white">1. Scene 1 (broken-signup) → [Approve]</p>
                  <p className="text-sm text-zinc-300">Catch 3 silent blockers + preview diff + record dry-run audit log.</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-300" />
                <div>
                  <p className="font-semibold text-white">2. Scene 3 (clean-ready)</p>
                  <p className="text-sm text-zinc-300">Verify READY TO LAUNCH: YES while auto_started remains false.</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" />
                <div>
                  <p className="font-semibold text-white">3. Scene 4a &amp; 4b (DO_NOT_SHIP &amp; INVALID_SRM)</p>
                  <p className="text-sm text-zinc-300">Block inconclusive lifts and catch 820:380 sample ratio mismatch.</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-indigo-300" />
                <div>
                  <p className="font-semibold text-white">4. Scene 5 Stale Flags &amp; Agent Chat</p>
                  <p className="text-sm text-zinc-300">Protect active experiments and route natural prompts via Verified LLM.</p>
                </div>
              </div>
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                href="/"
                className="inline-flex h-11 items-center gap-2 rounded-lg bg-emerald-500 px-6 text-sm font-semibold text-zinc-950 shadow-lg transition-colors hover:bg-emerald-400"
              >
                <Play className="h-4 w-4" />
                Open Live Demo
              </Link>
              <a
                href="https://github.com/AkshitTrivedi/flag-health-agent"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-11 items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-5 text-sm font-medium text-zinc-200 hover:bg-zinc-800"
              >
                GitHub Repository
                <ExternalLink className="h-4 w-4" />
              </a>
            </div>
          </section>
        )}
      </main>

      {/* Bottom Navigation Footer */}
      <footer className="relative z-10 flex flex-wrap items-center justify-between gap-4 border-t border-zinc-800/80 px-6 py-3.5 md:px-12">
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => goTo(index - 1)}
            disabled={index === 0}
            aria-label="Previous slide"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Prev
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => goTo(index + 1)}
            disabled={index === TOTAL_SLIDES - 1}
            aria-label="Next slide"
          >
            Next
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
          <span className="ml-2 font-mono text-xs text-zinc-300">
            {index + 1} / {TOTAL_SLIDES}
          </span>
        </div>

        <div className="flex items-center gap-2" role="tablist" aria-label="Slide navigation">
          {Array.from({ length: TOTAL_SLIDES }).map((_, slideIdx) => (
            <button
              key={slideIdx}
              type="button"
              onClick={() => goTo(slideIdx)}
              aria-label={`Go to slide ${slideIdx + 1}`}
              aria-current={slideIdx === index ? "step" : undefined}
              className={`h-2.5 cursor-pointer rounded-full transition-all ${
                slideIdx === index
                  ? "w-7 bg-indigo-400"
                  : "w-2.5 bg-zinc-700 hover:bg-zinc-500"
              }`}
            />
          ))}
        </div>

        <p className="hidden text-xs text-zinc-400 md:block">
          Keys: &larr; / &rarr; / Space · F fullscreen
        </p>
      </footer>
    </div>
  );
}
