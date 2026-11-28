"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { AlertCircle, Bot, MessageSquare, Send, User, Wrench, X } from "lucide-react";
import { LLMMetaBadges } from "@/components/FindingsCard";
import { FormattedProse } from "@/lib/formatText";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AgentChatResponse, ApprovalRecord, ProposedAction } from "@/lib/types";

const QUICK_PROMPTS = [
  "Check signup-button-test before launch",
  "Are pricing-banner results safe to ship?",
  "Find stale flags at 100%",
];

interface ChatTurn {
  id: string;
  question: string;
  response: AgentChatResponse;
}

interface ChatPanelProps {
  sceneId: string;
  approvalsById?: Record<string, ApprovalRecord>;
  onSelectAction?: (action: ProposedAction) => void;
  onAgentResponse: (response: AgentChatResponse) => void;
}

function extractChatActions(question: string, response: AgentChatResponse): ProposedAction[] {
  const payload = response as unknown as {
    report?: {
      findings?: Array<{
        check_id?: string;
        flag_key?: string;
        proposed_action?: ProposedAction | null;
      }>;
    };
  };
  const all: Array<{ key: string; action: ProposedAction }> = [];
  if (Array.isArray(payload?.report?.findings)) {
    for (const f of payload.report.findings) {
      if (f?.proposed_action) {
        all.push({
          key: (f.check_id || f.flag_key || "").toUpperCase(),
          action: f.proposed_action,
        });
      }
    }
  }
  if (all.length === 0) return [];

  const mentioned = question.toUpperCase().match(/\b([CR]\d+)\b/g);
  if (mentioned && mentioned.length > 0) {
    const matched = all.filter((item) => mentioned.includes(item.key)).map((item) => item.action);
    if (matched.length > 0) return matched;
  }
  return all.slice(0, 3).map((item) => item.action);
}

export function ChatPanel({
  sceneId,
  approvalsById = {},
  onSelectAction,
  onAgentResponse,
}: ChatPanelProps) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const threadRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (threadRef.current) {
      threadRef.current.scrollTop = threadRef.current.scrollHeight;
    }
  }, [turns, loading]);

  async function submitQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setPendingQuestion(trimmed);
    setInput("");
    setError(null);
    try {
      if (typeof fetch !== "function") {
        throw new Error("Fetch API unavailable in this environment.");
      }
      let res = await fetch("/svc/api/agent/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: trimmed, scene_id: sceneId }),
      });
      if (res.status === 500) {
        res = await fetch("/svc/api/agent/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: trimmed, scene_id: sceneId }),
        });
      }
      if (!res.ok) {
        let message = `Agent request failed (HTTP ${res.status})`;
        try {
          const payload = (await res.json()) as { detail?: string };
          if (payload.detail) message = payload.detail;
        } catch {
          // keep fallback HTTP error message
        }
        throw new Error(message);
      }
      const data = (await res.json()) as AgentChatResponse;
      setTurns((prev) => [
        ...prev,
        {
          id: `${Date.now()}-${prev.length}`,
          question: trimmed,
          response: data,
        },
      ]);
      onAgentResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach Flag Health Agent.");
    } finally {
      setLoading(false);
      setPendingQuestion(null);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitQuestion(input);
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Open Agent Investigation Chat"
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2.5 rounded-full bg-indigo-600 px-4 py-3 text-sm font-medium text-white shadow-lg transition hover:bg-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-400 focus:ring-offset-2 dark:bg-indigo-500 dark:hover:bg-indigo-400"
      >
        <MessageSquare className="h-4 w-4" />
        <span>Ask Agent</span>
        {turns.length > 0 && (
          <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-white/20 px-1.5 text-xs font-semibold">
            {turns.length}
          </span>
        )}
      </button>
    );
  }

  return (
    <Card className="fixed bottom-5 right-5 z-40 flex max-h-[calc(100vh-2.5rem)] w-[min(430px,calc(100vw-2rem))] flex-col overflow-hidden shadow-2xl">
      <CardHeader className="shrink-0 border-b border-slate-200 dark:border-zinc-800">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-300" />
            <CardTitle className="text-slate-900 dark:text-white">Agent Investigation Chat</CardTitle>
          </div>
          <div className="flex items-center gap-1.5">
            <Badge variant="info" className="shrink-0">
              Tool Router + Verifier
            </Badge>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close Agent Investigation Chat"
              className="rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-zinc-800 dark:hover:text-zinc-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <p className="text-xs text-slate-500 dark:text-zinc-300">
          Ask in plain English; the agent routes to the right deterministic check and syncs the report view.
        </p>
      </CardHeader>

      <CardContent className="flex min-h-0 flex-1 flex-col gap-0 p-0">
        <div
          ref={threadRef}
          className="flex min-h-[160px] flex-1 flex-col gap-4 overflow-y-auto bg-slate-50/50 p-5 dark:bg-zinc-950/40"
        >
          {turns.length === 0 && !loading && (
            <div className="flex items-start gap-2.5">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/15 text-indigo-600 dark:text-indigo-300">
                <Bot className="h-4 w-4" />
              </div>
              <div className="max-w-[85%] rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-600 shadow-xs dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
                Ask me to run a pre-launch check, inspect experiment results, or find stale flags. I&apos;ll route to the right deterministic check and sync the report above.
              </div>
            </div>
          )}

          {turns.map((turn) => (
            <div key={turn.id} className="flex flex-col gap-3">
              {/* User bubble */}
              <div className="flex items-start justify-end gap-2.5">
                <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-xs dark:bg-indigo-500">
                  {turn.question}
                </div>
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700 dark:bg-zinc-800 dark:text-zinc-200">
                  <User className="h-3.5 w-3.5" />
                </div>
              </div>

              {/* Agent bubble */}
              <div className="flex items-start gap-2.5">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/15 text-indigo-600 dark:text-indigo-300">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="flex max-w-[88%] flex-col gap-2 rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-3 shadow-xs dark:border-zinc-800 dark:bg-zinc-900">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="info">
                      <Wrench className="h-3 w-3" />
                      {turn.response.tool_used}
                    </Badge>
                    <LLMMetaBadges meta={turn.response.llm_meta} />
                  </div>
                  <div className="text-sm text-slate-700 dark:text-zinc-200">
                    <FormattedProse
                      text={turn.response.answer}
                      className="leading-relaxed"
                    />
                  </div>
                  {!turn.response.llm_meta.verified &&
                    turn.response.llm_meta.mismatches.length > 0 && (
                      <div className="rounded border border-amber-500/40 bg-amber-500/10 p-2 text-xs text-amber-200">
                        Verifier flagged: {turn.response.llm_meta.mismatches.join(" | ")}
                      </div>
                    )}
                  {onSelectAction && (() => {
                    const chatActions = extractChatActions(turn.question, turn.response);
                    if (chatActions.length === 0) return null;
                    return (
                      <div className="mt-1 flex flex-col gap-1.5 border-t border-slate-200 pt-2 dark:border-zinc-800">
                        {chatActions.map((action) => {
                          const existing = approvalsById[action.action_id];
                          return (
                            <div
                              key={action.action_id}
                              className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs dark:bg-zinc-950/70"
                            >
                              <span className="truncate font-medium text-slate-700 dark:text-zinc-200">
                                {action.label}
                              </span>
                              {existing ? (
                                <Badge
                                  variant={existing.status === "rejected" ? "blocker" : "ok"}
                                  className="shrink-0"
                                >
                                  {existing.status}
                                </Badge>
                              ) : (
                                <Button
                                  type="button"
                                  size="sm"
                                  className="h-7 shrink-0 px-2.5 text-xs"
                                  onClick={() => onSelectAction(action)}
                                >
                                  Approve
                                </Button>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    );
                  })()}
                </div>
              </div>
            </div>
          ))}

          {loading && pendingQuestion && (
            <div className="flex flex-col gap-3">
              <div className="flex items-start justify-end gap-2.5">
                <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-xs dark:bg-indigo-500">
                  {pendingQuestion}
                </div>
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700 dark:bg-zinc-800 dark:text-zinc-200">
                  <User className="h-3.5 w-3.5" />
                </div>
              </div>
              <div className="flex items-start gap-2.5">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/15 text-indigo-600 dark:text-indigo-300">
                  <Bot className="h-4 w-4 animate-pulse" />
                </div>
                <div className="flex items-center gap-2 rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-500 shadow-xs dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-400">
                  <span>Thinking</span>
                  <span className="flex items-center gap-1" aria-hidden="true">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-500 [animation-delay:-0.3s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-500 [animation-delay:-0.15s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-500" />
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="mx-5 mt-3 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex shrink-0 flex-col gap-3 border-t border-slate-200 bg-white/80 p-4 dark:border-zinc-800 dark:bg-zinc-950/60">
          <div className="flex flex-wrap gap-1.5">
            {QUICK_PROMPTS.map((prompt) => (
              <Button
                key={prompt}
                type="button"
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => void submitQuestion(prompt)}
                className="h-7 rounded-full text-xs"
              >
                {prompt}
              </Button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Flag Health Agent (e.g. Check signup-button-test before launch)..."
              aria-label="Ask Flag Health Agent"
              disabled={loading}
              className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm leading-5 text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-zinc-700/80 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder:text-zinc-400 dark:focus:border-indigo-400 dark:focus:ring-indigo-400/40 sm:flex-1"
            />
            <Button
              type="submit"
              disabled={loading || !input.trim()}
              className="w-full shrink-0 sm:w-auto"
            >
              <Send className="h-3.5 w-3.5" />
              {loading ? "Routing..." : "Ask Agent"}
            </Button>
          </form>
        </div>
      </CardContent>
    </Card>
  );
}
