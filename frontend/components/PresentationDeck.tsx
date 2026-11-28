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
                Toggle Wars · Track 02 · AI Agents &amp; Feature Flags
              </p>
              <h1 className="mt-4 text-4xl font-bold tracking-tight text-white sm:text-6xl">
                Flag Health <span className="text-indigo-400">Agent</span>
              </h1>
              <p className="mt-5 max-w-xl text-lg leading-relaxed text-zinc-200 sm:text-xl">
                Your safety co-pilot for Flagsmith feature flags and A/B experiments — catches hidden setup bugs before launch, translates test results, and safely cleans up old flags.
              </p>
              <div className="mt-6 rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-5 py-3.5 text-base font-semibold text-indigo-200">
                The model explains. Code decides. A human acts.
              </div>
              <div className="mt-6 flex flex-wrap gap-2 text-xs text-zinc-300">
                <Badge variant="neutral">Before-Launch Checks</Badge>
                <Badge variant="neutral">Safe Test Results</Badge>
                <Badge variant="neutral">Old Flag Cleanup</Badge>
                <Badge variant="ok">You Always Approve</Badge>
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/75 p-5 shadow-2xl">
              <svg
                viewBox="0 0 460 390"
                className="w-full"
                role="img"
                aria-label="How Flag Health Agent works from reading your Flagsmith setup and app code through smart rule checks and fact verification to human approval"
              >
                <rect x="30" y="18" width="185" height="62" rx="12" fill="#18181b" stroke="#6366f1" strokeWidth="1.5" />
                <text x="122" y="45" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">Your Flagsmith Setup</text>
                <text x="122" y="64" textAnchor="middle" fill="#a1a1aa" fontSize="11">Goals · Variants · Test Numbers</text>

                <rect x="245" y="18" width="185" height="62" rx="12" fill="#18181b" stroke="#6366f1" strokeWidth="1.5" />
                <text x="337" y="45" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">Your App Code</text>
                <text x="337" y="64" textAnchor="middle" fill="#a1a1aa" fontSize="11">Python &amp; TypeScript Files</text>

                <path d="M122 80 L195 128" stroke="#6366f1" strokeWidth="2" fill="none" />
                <path d="M337 80 L265 128" stroke="#6366f1" strokeWidth="2" fill="none" />

                <rect x="55" y="128" width="350" height="68" rx="12" fill="#1e1b4b" stroke="#818cf8" strokeWidth="2" />
                <text x="230" y="156" textAnchor="middle" fill="#ffffff" fontSize="15" fontWeight="700">Rule Engine (Zero Guessing)</text>
                <text x="230" y="177" textAnchor="middle" fill="#c7d2fe" fontSize="12">Finds typos, missing tracking &amp; uneven splits</text>

                <path d="M230 196 L230 226" stroke="#818cf8" strokeWidth="2" fill="none" />

                <rect x="55" y="226" width="350" height="60" rx="12" fill="#18181b" stroke="#f59e0b" strokeWidth="1.5" />
                <text x="230" y="252" textAnchor="middle" fill="#ffffff" fontSize="14" fontWeight="600">Plain-English AI Explainer + Fact-Checker</text>
                <text x="230" y="271" textAnchor="middle" fill="#fcd34d" fontSize="11">Explains fixes clearly &amp; checks every number shown</text>

                <path d="M230 286 L230 314" stroke="#10b981" strokeWidth="2" fill="none" />

                <rect x="55" y="314" width="350" height="60" rx="12" fill="#064e3b" stroke="#10b981" strokeWidth="2" />
                <text x="230" y="340" textAnchor="middle" fill="#ffffff" fontSize="15" fontWeight="700">Human Clicks [Approve]</text>
                <text x="230" y="359" textAnchor="middle" fill="#6ee7b7" fontSize="11">Shows exact preview · Audit Log · Never auto-launches</text>
              </svg>
            </div>
          </section>
        )}

        {index === 1 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Why Teams Need This
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Three days later: <span className="text-rose-400">still collecting data.</span>
            </h2>
            <p className="mt-4 max-w-3xl text-lg text-zinc-300">
              Priya launches a simple button test on her signup page. Nothing crashes and no error alerts fire — yet zero clicks get counted. Once a Flagsmith experiment ends, it cannot be restarted.
            </p>

            <div className="mt-8 grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">Launch Blocker · C1</Badge>
                  <code className="font-mono text-xs text-rose-200">src/signupHandler.ts:9</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">1-Letter Typo Drops Conversions</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  Flagsmith listens for <code>signup_completed</code>, while the app sends <code>signup_complete</code>. Every single signup click is quietly ignored.
                </p>
              </div>

              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">Launch Blocker · C2</Badge>
                  <code className="font-mono text-xs text-rose-200">src/SignupButton.tsx:11</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Missing View Tracking</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  The button shows the test text, but forgets to tell Flagsmith which version the user actually saw — so Flagsmith counts zero views.
                </p>
              </div>

              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="blocker">Launch Blocker · C8</Badge>
                  <code className="font-mono text-xs text-rose-200">src/initFlagsmith.ts:6</code>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Analytics Switched Off</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  One setting (<code>enableEvents: false</code>) turns off all event reporting across the whole app without throwing any warning.
                </p>
              </div>

              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
                <div className="flex items-center justify-between">
                  <Badge variant="warning">Caution · C4</Badge>
                  <span className="text-xs font-medium text-amber-200">Test Plan</span>
                </div>
                <h3 className="mt-3 text-lg font-semibold text-white">Vague Success Goal</h3>
                <p className="mt-1.5 text-sm text-zinc-200">
                  Writing <code>&quot;improve signups&quot;</code> doesn&apos;t say which metric proves success, how big a jump is needed, or how many days to run.
                </p>
              </div>
            </div>
          </section>
        )}

        {index === 2 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              How It Helps
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              One Agent, <span className="text-indigo-400">Three Lifecycle Tools</span>
            </h2>
            <p className="mt-3 max-w-3xl text-base text-zinc-300">
              Ask in plain English. Fast rule checks catch bugs and do all the math — then the AI explains what to fix in clear, everyday words.
            </p>

            <div className="mt-8 grid gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-indigo-300">
                  <SearchCheck className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">1 · Before Launch</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Pre-Launch Safety Check</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Compares your Flagsmith dashboard setup directly with your code to catch event typos, missing view tracking, mismatched user IDs, and turned-off analytics before going live.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-emerald-300">
                  <BarChart3 className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">2 · After Launch</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Results Translator</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Stops teams from shipping risky false winners — checks minimum traffic, verifies if gains could still flip negative, catches unfair 50/50 splits, and gives a clear Ship / Wait verdict.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <div className="flex items-center gap-2 text-amber-300">
                  <Trash2 className="h-5 w-5" />
                  <span className="text-xs font-semibold uppercase tracking-wider">3 · Cleanup Crew</span>
                </div>
                <h3 className="mt-3 text-xl font-semibold text-white">Stale Flag Finder</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">
                  Scans Flagsmith and your codebase to list finished 100% flags and dead unused toggles safe to archive — while automatically protecting active experiments.
                </p>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-5 py-4 text-sm text-emerald-100">
              <span>
                <strong>Built-in Fact-Checker + Human Lock:</strong> Every AI reply is verified against real file paths and percentages before you see it — nothing auto-launches.
              </span>
              <Badge variant="ok" className="shrink-0">
                Zero Guessing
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
              Built around <span className="text-indigo-400">how Flagsmith actually works</span>
            </h2>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Matches Real Tracked Events</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Looks up the exact event key stored inside each Flagsmith metric (not just its label) so typos get caught immediately.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Strict Never-Auto-Launch Guard</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Follows Flagsmith&apos;s own safety rule: the agent can inspect flags and preview fixes, but is blocked in code from ever starting or ending live tests.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Flagsmith&apos;s Exact Win Bar</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Uses the same 95% win-probability standard, uncertainty range, and traffic-balance test built into Flagsmith&apos;s experimentation engine.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Guards Real-World Pitfalls</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Handles missing split data gracefully and warns you if checking results during the first 7 days creates false alarms.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Python &amp; React SDK Ready</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Understands modern Flagsmith SDKs for both Python backends and React / TypeScript frontends out of the box.
                </p>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <h3 className="text-base font-semibold text-white">Zero-Setup Practice Mode</h3>
                <p className="mt-2 text-sm text-zinc-300">
                  Connects to live Flagsmith accounts OR runs immediately on 6 realistic Flagsmith replay scenes with no setup required.
                </p>
              </div>
            </div>
          </section>
        )}

        {index === 4 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              How We Built It
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Tested Carefully &amp; <span className="text-indigo-400">Built With Backup AI</span>
            </h2>

            <div className="mt-8 grid gap-5 md:grid-cols-3">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="ok">100+ Automated Checks</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Verified Every Step</h3>
                <ul className="mt-3 space-y-2 text-sm text-zinc-300">
                  <li>• <strong>100</strong> backend tests covering rules &amp; edge cases</li>
                  <li>• <strong>UI tests</strong> verifying buttons, chat &amp; approvals</li>
                  <li>• <strong>Browser checks</strong> guarding layout on desktop &amp; mobile</li>
                </ul>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="info">4 Automatic AI Backups</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Never Goes Down</h3>
                <ul className="mt-3 space-y-2 text-xs text-zinc-300">
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <strong>NVIDIA Nemotron</strong></span>
                    <span className="shrink-0 font-mono text-zinc-400">~0.8s</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <strong>Groq Qwen</strong> (Primary)</span>
                    <span className="shrink-0 font-mono text-zinc-400">~1.2s</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <strong>OpenRouter Free</strong></span>
                    <span className="shrink-0 font-mono text-zinc-400">~1.4s</span>
                  </li>
                  <li className="flex items-center justify-between gap-2">
                    <span className="truncate">• <strong>Google Gemini Flash</strong></span>
                    <span className="shrink-0 font-mono text-zinc-400">~1.6s</span>
                  </li>
                </ul>
              </div>

              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <Badge variant="neutral">Live Cloud Architecture</Badge>
                <h3 className="mt-3 text-lg font-semibold text-white">Clean Web + Python App</h3>
                <ul className="mt-3 space-y-2 text-sm text-zinc-300">
                  <li>• Fast interactive web dashboard &amp; chat UI</li>
                  <li>• Python rule brain checks every condition first</li>
                  <li>• Safe Dry-Run toggle previews diffs before editing</li>
                </ul>
              </div>
            </div>
          </section>
        )}

        {index === 5 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Real Numbers &amp; Honesty
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Fast Audits. <span className="text-emerald-400">Honest Limits.</span>
            </h2>

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">8.20s</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Time to audit all 6 scenarios — vs ~56 minutes by hand (~410× faster)
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">100/100</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Automated safety tests passing after our final code updates
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-indigo-300">6/6</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Demo scenarios passing automated AI fact-checking with zero false claims
                </p>
              </div>
              <div className="rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-5">
                <p className="text-4xl font-bold text-emerald-400">0</p>
                <p className="mt-2 text-sm text-zinc-300">
                  Autonomous experiment launches — a human always holds the start button
                </p>
              </div>
            </div>

            <div className="mt-6 rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-amber-200">
                What It Does Not Pretend To Do
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-zinc-200">
                Our code scanner checks exact event names written directly in your code (rather than event names built dynamically at runtime), and the public cloud demo runs in safe Dry-Run mode so visitors can preview code fixes without altering shared files.
              </p>
            </div>
          </section>
        )}

        {index === 6 && (
          <section>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-300">
              Let&apos;s See It Live
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-5xl">
              Now let&apos;s run the <span className="text-emerald-400">Live App</span>
            </h2>
            <p className="mt-3 max-w-3xl text-base text-zinc-300">
              Watch four quick scenarios in action — catching hidden setup bugs, protecting test math, cleaning up old flags, and keeping humans in charge:
            </p>

            <div className="mt-6 grid gap-3 md:grid-cols-2">
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
                <div>
                  <p className="font-semibold text-white">1. Broken Signup Test → Click [Approve]</p>
                  <p className="text-sm text-zinc-300">Catch 3 silent blockers, inspect the exact diff preview, and log a safe Dry-Run approval.</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-300" />
                <div>
                  <p className="font-semibold text-white">2. Clean Ready Launch</p>
                  <p className="text-sm text-zinc-300">See every check turn green while the agent still waits for you to start the test in Flagsmith.</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" />
                <div>
                  <p className="font-semibold text-white">3. Risky &amp; Skewed Results</p>
                  <p className="text-sm text-zinc-300">Stop inconclusive tests early (DO_NOT_SHIP) and catch a broken 50/50 split (SRM).</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl border border-zinc-700/80 bg-zinc-900/75 p-4">
                <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-indigo-300" />
                <div>
                  <p className="font-semibold text-white">4. Old Flag Cleanup &amp; Plain Chat</p>
                  <p className="text-sm text-zinc-300">Clean up 100%-rolled-out flags safely while protecting live tests, using everyday chat.</p>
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
