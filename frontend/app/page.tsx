"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Flag,
  SearchCheck,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type ToolMode = "prelaunch" | "results" | "stale";

interface HealthPayload {
  status: string;
  python_version?: string;
  dependencies?: {
    flagsmith_configured: boolean;
    llm_configured: boolean;
  };
}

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

export default function Home() {
  const [activeTool, setActiveTool] = useState<ToolMode>("prelaunch");
  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [healthState, setHealthState] = useState<"checking" | "online" | "offline">(
    "checking"
  );

  useEffect(() => {
    let active = true;
    if (typeof fetch !== "function") {
      return;
    }
    fetch("/svc/api/health")
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as HealthPayload;
      })
      .then((payload) => {
        if (!active) return;
        setHealth(payload);
        setHealthState(payload.status === "ok" ? "online" : "offline");
      })
      .catch(() => {
        if (!active) return;
        setHealthState("offline");
      });
    return () => {
      active = false;
    };
  }, []);

  const currentTool = TOOL_TABS.find((t) => t.id === activeTool) ?? TOOL_TABS[0];

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <header className="border-b border-zinc-800/80 bg-zinc-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-500/40 bg-indigo-500/15 text-indigo-300">
              <Flag className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-white">
                Flag Health Agent
              </h1>
              <p className="text-xs text-zinc-400">
                The model explains. Code decides. A human acts.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant={
                healthState === "online"
                  ? "ok"
                  : healthState === "offline"
                    ? "warning"
                    : "neutral"
              }
            >
              <Activity className="h-3.5 w-3.5" />
              {healthState === "online"
                ? `API Online (Python ${health?.python_version ?? "3.13"})`
                : healthState === "offline"
                  ? "API Offline"
                  : "Checking API..."}
            </Badge>
            <Badge variant={health?.dependencies?.flagsmith_configured ? "ok" : "neutral"}>
              <ShieldCheck className="h-3.5 w-3.5" />
              {health?.dependencies?.flagsmith_configured
                ? "Flagsmith Connected"
                : "Flagsmith Fixture Mode"}
            </Badge>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-6 px-6 py-8 md:grid-cols-[260px_1fr]">
        <aside className="flex flex-col gap-2">
          <p className="px-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Agent Lifecycle Tools
          </p>
          {TOOL_TABS.map((tab) => {
            const Icon = tab.icon;
            const selected = tab.id === activeTool;
            return (
              <Button
                key={tab.id}
                type="button"
                variant={selected ? "default" : "ghost"}
                onClick={() => setActiveTool(tab.id)}
                className="h-auto justify-start px-3 py-2.5 text-left"
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{tab.label}</span>
              </Button>
            );
          })}
        </aside>

        <section className="flex flex-col gap-5">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle>{currentTool.label}</CardTitle>
                <Badge variant="info">Human Approval Required</Badge>
              </div>
              <p className="text-sm text-zinc-400">{currentTool.subtitle}</p>
            </CardHeader>
            <CardContent>
              <div className="rounded-lg border border-dashed border-zinc-800 bg-zinc-950/70 p-6 text-sm text-zinc-300">
                <div className="flex items-center gap-2 font-medium text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>Milestone 0 Workspace Ready</span>
                </div>
                <p className="mt-2 text-zinc-400">
                  Next.js 16 frontend and FastAPI (Python 3.13) backend are wired via{" "}
                  <code className="rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-xs text-zinc-200">
                    /svc/api/health
                  </code>
                  . Milestone 1 will connect live Flagsmith experiment checks, code
                  scanning, and interactive Approve actions here.
                </p>
              </div>
            </CardContent>
          </Card>
        </section>
      </main>
    </div>
  );
}
