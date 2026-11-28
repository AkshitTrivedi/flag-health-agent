"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  ChevronDown,
  Flag,
  Moon,
  Play,
  Presentation,
  SearchCheck,
  ShieldAlert,
  ShieldCheck,
  Sun,
  Trash2,
} from "lucide-react";
import { ApprovalAuditLog, ApprovalDialog } from "@/components/ApprovalDialog";
import { ChatPanel } from "@/components/ChatPanel";
import { FindingsCard } from "@/components/FindingsCard";
import { ResultsPanel } from "@/components/ResultsPanel";
import { StaleFlagsTable } from "@/components/StaleFlagsTable";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  DEMO_SCENES,
  type AgentChatResponse,
  type ApprovalRecord,
  type HealthPayload,
  type PreLaunchResponse,
  type ProposedAction,
  type ResultsResponse,
  type StaleResponse,
  type ToolMode,
} from "@/lib/types";

const TOOL_TABS: Array<{
  id: ToolMode;
  label: string;
  subtitle: string;
  icon: typeof SearchCheck;
}> = [
  {
    id: "prelaunch",
    label: "Pre-launch Check",
    subtitle: "Verify Flagsmith metrics, exposure calls, and identifiers before launch",
    icon: SearchCheck,
  },
  {
    id: "results",
    label: "Post-launch Results",
    subtitle: "Check sample floors, Bayesian win probability, credible intervals, and SRM",
    icon: BarChart3,
  },
  {
    id: "stale",
    label: "Stale Flags",
    subtitle: "Find 100%-rolled-out or unreferenced flags ready for safe cleanup",
    icon: Trash2,
  },
];

const DEFAULT_SCENE_BY_MODE: Record<ToolMode, string> = {
  prelaunch: "broken-signup",
  results: "results-inconclusive",
  stale: "stale-flags",
};

async function postJson<T>(
  url: string,
  body: Record<string, unknown>,
  signal?: AbortSignal
): Promise<T> {
  if (typeof fetch !== "function") {
    throw new Error("Fetch API unavailable");
  }
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const payload = (await res.json()) as { detail?: string };
      if (payload.detail) detail = payload.detail;
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

type AuditResult =
  | { mode: "prelaunch"; payload: PreLaunchResponse }
  | { mode: "results"; payload: ResultsResponse }
  | { mode: "stale"; payload: StaleResponse };

async function executeAudit(
  mode: ToolMode,
  sceneId: string,
  signal?: AbortSignal
): Promise<AuditResult> {
  if (mode === "prelaunch") {
    const payload = await postJson<PreLaunchResponse>(
      "/svc/api/check",
      { scene_id: sceneId },
      signal
    );
    return { mode: "prelaunch", payload };
  }
  if (mode === "results") {
    const payload = await postJson<ResultsResponse>(
      "/svc/api/results",
      { scene_id: sceneId },
      signal
    );
    return { mode: "results", payload };
  }
  const payload = await postJson<StaleResponse>(
    "/svc/api/stale",
    {
      scene_id: sceneId,
      use_live_flagsmith: sceneId === "live-flagsmith-stale",
    },
    signal
  );
  return { mode: "stale", payload };
}

function formatAuditError(err: unknown): string {
  return err instanceof Error
    ? `Backend check unavailable (${err.message}).`
    : "Backend check unavailable.";
}

export default function Home() {
  const [activeTool, setActiveTool] = useState<ToolMode>("prelaunch");
  const [selectedSceneId, setSelectedSceneId] = useState<string>("broken-signup");
  const [dryRun, setDryRun] = useState<boolean>(true);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window === "undefined") return "light";
    const saved = window.localStorage.getItem("flag-health-theme");
    if (saved === "dark" || saved === "light") return saved;
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  });

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("flag-health-theme", next);
    }
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", next === "dark");
    }
  }

  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [healthState, setHealthState] = useState<"checking" | "online" | "offline">(
    "checking"
  );

  const [prelaunchData, setPrelaunchData] = useState<PreLaunchResponse | null>(null);
  const [resultsData, setResultsData] = useState<ResultsResponse | null>(null);
  const [staleData, setStaleData] = useState<StaleResponse | null>(null);

  const [auditLoading, setAuditLoading] = useState<boolean>(
    typeof fetch === "function"
  );
  const [auditError, setAuditError] = useState<string | null>(null);
  const [lastAuditedAt, setLastAuditedAt] = useState<string>("");

  const [approvalsById, setApprovalsById] = useState<Record<string, ApprovalRecord>>({});
  const [auditLog, setAuditLog] = useState<ApprovalRecord[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const raw = window.localStorage.getItem("flag-health-audit-log");
      return raw ? (JSON.parse(raw) as ApprovalRecord[]) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      window.localStorage.setItem("flag-health-audit-log", JSON.stringify(auditLog));
    } catch {
      // ignore storage quota errors
    }
  }, [auditLog]);

  const [pendingAction, setPendingAction] = useState<ProposedAction | null>(null);
  const [dialogOpen, setDialogOpen] = useState<boolean>(false);
  const [approvalSubmitting, setApprovalSubmitting] = useState<boolean>(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);

  const mergeApprovals = useCallback((records?: ApprovalRecord[]) => {
    if (!records || records.length === 0) return;
    setApprovalsById((prev) => {
      const next = { ...prev };
      for (const rec of records) {
        const existing = next[rec.action_id];
        if (
          !existing ||
          existing.status === "pending" ||
          rec.status !== "pending"
        ) {
          next[rec.action_id] = rec;
        }
      }
      return next;
    });
  }, []);

  const applyAuditResult = useCallback(
    (result: AuditResult) => {
      setLastAuditedAt(
        new Intl.DateTimeFormat("en-US", {
          month: "short",
          day: "numeric",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        }).format(new Date())
      );
      if (result.mode === "prelaunch") {
        setPrelaunchData(result.payload);
        mergeApprovals(result.payload.approvals);
      } else if (result.mode === "results") {
        setResultsData(result.payload);
      } else {
        setStaleData(result.payload);
        mergeApprovals(result.payload.approvals);
      }
    },
    [mergeApprovals]
  );

  const runAudit = useCallback(
    async (mode: ToolMode, sceneId: string, signal?: AbortSignal) => {
      setAuditLoading(true);
      setAuditError(null);
      try {
        const result = await executeAudit(mode, sceneId, signal);
        if (signal?.aborted) return;
        applyAuditResult(result);
      } catch (err) {
        if (signal?.aborted) return;
        setAuditError(formatAuditError(err));
      } finally {
        if (!signal?.aborted) {
          setAuditLoading(false);
        }
      }
    },
    [applyAuditResult]
  );

  useEffect(() => {
    if (typeof fetch !== "function") {
      return;
    }
    const controller = new AbortController();

    fetch("/svc/api/health", { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as HealthPayload;
      })
      .then((payload) => {
        if (controller.signal.aborted) return;
        setHealth(payload);
        setHealthState(payload.status === "ok" ? "online" : "offline");
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setHealthState("offline");
      });

    executeAudit("prelaunch", "broken-signup", controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        applyAuditResult(result);
        setAuditError(null);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setAuditError(formatAuditError(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setAuditLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [applyAuditResult]);

  function handleSelectTool(mode: ToolMode) {
    setActiveTool(mode);
    const currentScene = DEMO_SCENES.find((s) => s.id === selectedSceneId);
    const targetSceneId =
      currentScene && currentScene.toolMode === mode
        ? currentScene.id
        : mode === "prelaunch" && prelaunchData
          ? prelaunchData.scene_id
          : mode === "results" && resultsData
            ? resultsData.scene_id
            : mode === "stale" && staleData
              ? staleData.scene_id
              : DEFAULT_SCENE_BY_MODE[mode];

    setSelectedSceneId(targetSceneId);

    const hasCachedData =
      (mode === "prelaunch" && prelaunchData !== null) ||
      (mode === "results" && resultsData !== null) ||
      (mode === "stale" && staleData !== null);

    if (!hasCachedData) {
      void runAudit(mode, targetSceneId);
    }
  }

  function handleSceneChange(sceneId: string) {
    const matched = DEMO_SCENES.find((s) => s.id === sceneId);
    const nextMode = matched?.toolMode ?? activeTool;
    setSelectedSceneId(sceneId);
    setActiveTool(nextMode);
    void runAudit(nextMode, sceneId);
  }

  function handleOpenApprove(action: ProposedAction) {
    setPendingAction(action);
    setApprovalError(null);
    setDialogOpen(true);
  }

  async function handleConfirmApprove(action: ProposedAction) {
    setApprovalSubmitting(true);
    setApprovalError(null);
    try {
      const record = await postJson<ApprovalRecord>(
        `/svc/api/approve/${encodeURIComponent(action.action_id)}`,
        { dry_run: dryRun }
      );
      setApprovalsById((prev) => ({
        ...prev,
        [record.action_id]: record,
      }));
      setAuditLog((prev) => [...prev, record]);
      setDialogOpen(false);
      setPendingAction(null);
    } catch (err) {
      setApprovalError(
        err instanceof Error ? err.message : "Failed to submit approval."
      );
    } finally {
      setApprovalSubmitting(false);
    }
  }

  function handleAgentResponse(resp: AgentChatResponse) {
    const sourceMode =
      resp.scene_id === "live-flagsmith-stale" ? "flagsmith_live" : "fixture";

    setActiveTool(resp.tool_mode);
    if (resp.scene_id && DEMO_SCENES.some((s) => s.id === resp.scene_id)) {
      setSelectedSceneId(resp.scene_id);
    }

    if (resp.prelaunch_report) {
      setPrelaunchData({
        scene_id: resp.scene_id,
        source_mode: sourceMode,
        report: resp.prelaunch_report,
        explanation: resp.answer,
        llm_meta: resp.llm_meta,
        approvals: resp.approvals ?? [],
      });
      mergeApprovals(resp.approvals);
    }
    if (resp.results_report) {
      setResultsData({
        scene_id: resp.scene_id,
        source_mode: sourceMode,
        report: resp.results_report,
        explanation: resp.answer,
        llm_meta: resp.llm_meta,
      });
    }
    if (resp.stale_report) {
      setStaleData({
        scene_id: resp.scene_id,
        source_mode: sourceMode,
        report: resp.stale_report,
        explanation: resp.answer,
        llm_meta: resp.llm_meta,
        approvals: resp.approvals ?? [],
      });
      mergeApprovals(resp.approvals);
    }
  }

  const currentTool = TOOL_TABS.find((t) => t.id === activeTool) ?? TOOL_TABS[0];
  const currentSceneMeta =
    DEMO_SCENES.find((s) => s.id === selectedSceneId) ?? DEMO_SCENES[0];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      <header className="border-b border-slate-200 bg-white/95 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-600 dark:border-indigo-500/40 dark:bg-indigo-500/15 dark:text-indigo-300">
              <Flag className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-slate-900 dark:text-white">
                Flag Health Agent
              </h1>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                The model explains. Code decides. A human acts.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              title="Backend API health and live Flagsmith Cloud connection status"
              className="hidden cursor-default items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-600 lg:inline-flex dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
            >
              <Activity
                className={`h-3.5 w-3.5 ${
                  healthState === "online"
                    ? "text-emerald-600 dark:text-emerald-400"
                    : healthState === "offline"
                      ? "text-amber-500"
                      : "text-slate-400"
                }`}
              />
              <span>
                {healthState === "online"
                  ? `API Online (Python ${health?.python_version ?? "3.13"})`
                  : healthState === "offline"
                    ? "API Offline"
                    : "Checking API..."}
              </span>
              <span className="text-slate-300 dark:text-zinc-700">·</span>
              <span>
                {health?.dependencies?.flagsmith_configured
                  ? "Flagsmith Connected"
                  : "Flagsmith Fixture Mode"}
              </span>
            </div>

            <button
              type="button"
              onClick={() => setDryRun((prev) => !prev)}
              aria-pressed={dryRun}
              title={
                dryRun
                  ? "Dry-Run Safety ON: previews code diffs without modifying files or Flagsmith"
                  : "Live Patch Mode: applies approved patches directly"
              }
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold tracking-wide transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                dryRun
                  ? "border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 dark:border-indigo-500/50 dark:bg-indigo-500/15 dark:text-indigo-200 dark:hover:bg-indigo-500/25"
                  : "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-500/50 dark:bg-amber-500/15 dark:text-amber-200 dark:hover:bg-amber-500/25"
              }`}
            >
              {dryRun ? (
                <ShieldCheck className="h-3.5 w-3.5" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5" />
              )}
              {dryRun ? "Dry-Run Safety ON" : "Live Patch Mode"}
            </button>

            <Link
              href="/presentation"
              title="Open the 7-slide Flag Health Agent overview deck"
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50/50 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 dark:border-zinc-700/80 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:border-indigo-400/60 dark:hover:bg-zinc-800 dark:hover:text-white"
            >
              <Presentation className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-300" />
              Presentation
            </Link>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
              title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 dark:border-zinc-700/80 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5 text-amber-300" />
              ) : (
                <Moon className="h-3.5 w-3.5 text-slate-600" />
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-6 px-6 py-7 md:grid-cols-[240px_1fr]">
        <aside className="flex flex-col gap-3 md:sticky md:top-6 md:self-start">
          <p className="px-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
            Agent Lifecycle Tools
          </p>
          <div className="flex flex-col gap-1">
            {TOOL_TABS.map((tab) => {
              const Icon = tab.icon;
              const selected = tab.id === activeTool;
              return (
                <Button
                  key={tab.id}
                  type="button"
                  variant={selected ? "default" : "ghost"}
                  onClick={() => handleSelectTool(tab.id)}
                  className="h-auto justify-start px-3 py-2 text-left"
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{tab.label}</span>
                </Button>
              );
            })}
          </div>

          <div className="mt-1 rounded-xl border border-slate-200 bg-white p-3.5 text-xs text-slate-600 dark:border-zinc-800 dark:bg-zinc-900/75 dark:text-zinc-300">
            <p className="font-semibold text-slate-900 dark:text-white">Human-in-the-Loop Guard</p>
            <p className="mt-1 leading-relaxed">
              {currentTool.subtitle}. Never auto-starts tests or modifies code without Approve.
            </p>
          </div>
        </aside>

        <section className="flex min-w-0 flex-col gap-5">
          <Card>
            <CardContent className="flex flex-col gap-2.5 p-5">
              <label
                htmlFor="scene-selector"
                className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400"
              >
                Demo Scene / Fixture Selector
              </label>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
                  <div className="relative w-full shrink-0 sm:w-[308px]">
                    <select
                      id="scene-selector"
                      value={selectedSceneId}
                      onChange={(e) => handleSceneChange(e.target.value)}
                      className="h-9 w-full cursor-pointer appearance-none truncate rounded-lg border border-slate-200 bg-white py-[7px] pl-3 pr-9 text-sm leading-5 text-slate-900 transition-colors hover:border-slate-300 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-zinc-700/80 dark:bg-zinc-950 dark:text-zinc-100 dark:hover:border-zinc-600 dark:focus:border-indigo-400 dark:focus:ring-indigo-400/40"
                    >
                      {DEMO_SCENES.filter((scene) => scene.toolMode === activeTool).map((scene) => (
                        <option
                          key={scene.id}
                          value={scene.id}
                          className="bg-white text-slate-900 dark:bg-zinc-950 dark:text-zinc-100"
                        >
                          {scene.label}
                        </option>
                      ))}
                    </select>
                    <ChevronDown
                      aria-hidden="true"
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 dark:text-zinc-400"
                    />
                  </div>
                  <span className="text-xs leading-snug text-slate-600 dark:text-zinc-300">
                    {currentSceneMeta.description}
                  </span>
                </div>

                <Button
                  type="button"
                  onClick={() => void runAudit(activeTool, selectedSceneId)}
                  disabled={auditLoading}
                  className="w-full shrink-0 sm:w-auto"
                >
                  <Play className="h-3.5 w-3.5" />
                  {auditLoading ? "Running..." : "Run Audit"}
                </Button>
              </div>
            </CardContent>
          </Card>

          {auditError && (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-200"
            >
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-300" />
              <span>{auditError}</span>
            </div>
          )}

          {activeTool === "prelaunch" &&
            (prelaunchData ? (
              <FindingsCard
                report={prelaunchData.report}
                explanation={prelaunchData.explanation}
                llmMeta={prelaunchData.llm_meta}
                auditedAt={lastAuditedAt}
                sourceMode={prelaunchData.source_mode}
                approvalsById={approvalsById}
                onSelectAction={(action) => handleOpenApprove(action)}
              />
            ) : (
              <Card className="border-zinc-700/80">
                <CardContent className="pt-5 text-sm text-zinc-300">
                  {auditLoading
                    ? "Running pre-launch experiment checks (C1–C8)..."
                    : "Select a pre-launch scene and click Run Audit to inspect findings."}
                </CardContent>
              </Card>
            ))}

          {activeTool === "results" &&
            (resultsData ? (
              <ResultsPanel
                report={resultsData.report}
                explanation={resultsData.explanation}
                llmMeta={resultsData.llm_meta}
                auditedAt={lastAuditedAt}
                sourceMode={resultsData.source_mode}
                approvalsById={approvalsById}
                onSelectAction={(action) => handleOpenApprove(action)}
              />
            ) : (
              <Card className="border-zinc-700/80">
                <CardContent className="pt-5 text-sm text-zinc-300">
                  {auditLoading
                    ? "Analyzing experiment results (R1–R5 & chi-square SRM)..."
                    : "Select a results scene and click Run Audit to inspect Bayesian metrics."}
                </CardContent>
              </Card>
            ))}

          {activeTool === "stale" &&
            (staleData ? (
              <StaleFlagsTable
                report={staleData.report}
                explanation={staleData.explanation}
                llmMeta={staleData.llm_meta}
                auditedAt={lastAuditedAt}
                sourceMode={staleData.source_mode}
                approvalsById={approvalsById}
                onSelectAction={(action) => handleOpenApprove(action)}
              />
            ) : (
              <Card className="border-zinc-700/80">
                <CardContent className="pt-5 text-sm text-zinc-300">
                  {auditLoading
                    ? "Scanning Flagsmith flags and code references..."
                    : "Select Scene 5 and click Run Audit to inspect stale flags."}
                </CardContent>
              </Card>
            ))}

          <ApprovalAuditLog
            entries={auditLog}
            onClear={() => setAuditLog([])}
          />
        </section>

        <ChatPanel
          sceneId={selectedSceneId}
          approvalsById={approvalsById}
          onSelectAction={(action) => handleOpenApprove(action)}
          onAgentResponse={handleAgentResponse}
        />
      </main>

      <ApprovalDialog
        open={dialogOpen}
        action={pendingAction}
        approvalPreview={
          pendingAction ? approvalsById[pendingAction.action_id] ?? null : null
        }
        dryRun={dryRun}
        submitting={approvalSubmitting}
        error={approvalError}
        onConfirm={(action) => void handleConfirmApprove(action)}
        onCancel={() => {
          if (approvalSubmitting) return;
          setDialogOpen(false);
          setPendingAction(null);
          setApprovalError(null);
        }}
      />
    </div>
  );
}
