"use client";

import { useState, type FormEvent } from "react";
import { AlertCircle, Bot, MessageSquare, Send, Wrench } from "lucide-react";
import { LLMMetaBadges } from "@/components/FindingsCard";
import { FormattedProse } from "@/lib/formatText";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AgentChatResponse } from "@/lib/types";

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
  onAgentResponse: (response: AgentChatResponse) => void;
}

export function ChatPanel({ sceneId, onAgentResponse }: ChatPanelProps) {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  async function submitQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setError(null);
    try {
      if (typeof fetch !== "function") {
        throw new Error("Fetch API unavailable in this environment.");
      }
      const res = await fetch("/svc/api/agent/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: trimmed, scene_id: sceneId }),
      });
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
        {
          id: `${Date.now()}-${prev.length}`,
          question: trimmed,
          response: data,
        },
        ...prev,
      ]);
      setInput("");
      onAgentResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach Flag Health Agent.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitQuestion(input);
  }

  return (
    <Card>
      <CardHeader className="border-b border-slate-200 dark:border-zinc-800">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-300" />
            <CardTitle className="text-slate-900 dark:text-white">Agent Investigation Chat</CardTitle>
          </div>
          <Badge variant="info" className="shrink-0">
            Tool Router + Verifier
          </Badge>
        </div>
        <p className="text-xs text-slate-500 dark:text-zinc-300">
          Ask in plain English; the agent routes to the right deterministic check and syncs the report view.
        </p>
      </CardHeader>

      <CardContent className="flex flex-col gap-4 p-5">
        <div className="flex flex-wrap gap-2">
          {QUICK_PROMPTS.map((prompt) => (
            <Button
              key={prompt}
              type="button"
              variant="outline"
              size="sm"
              disabled={loading}
              onClick={() => void submitQuestion(prompt)}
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

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" />
            <span>{error}</span>
          </div>
        )}

        {turns.length > 0 && (
          <div className="flex flex-col gap-3">
            {turns.map((turn) => (
              <div
                key={turn.id}
                className="rounded-lg border border-slate-200 bg-slate-50/75 p-4 dark:border-zinc-700/80 dark:bg-zinc-950/80"
              >
                <div className="border-b border-slate-200 pb-2.5 dark:border-zinc-800/80">
                  <p className="text-xs font-semibold text-slate-500 dark:text-zinc-400">
                    You: <span className="font-normal text-slate-900 dark:text-zinc-200">{turn.question}</span>
                  </p>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Badge variant="info">
                    <Wrench className="h-3 w-3" />
                    {turn.response.tool_used}
                  </Badge>
                  <LLMMetaBadges meta={turn.response.llm_meta} />
                </div>

                <div className="mt-2.5 flex items-start gap-2 text-sm text-slate-700 dark:text-zinc-200">
                  <Bot className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-300" />
                  <FormattedProse
                    text={turn.response.answer}
                    className="leading-relaxed"
                  />
                </div>

                {!turn.response.llm_meta.verified &&
                  turn.response.llm_meta.mismatches.length > 0 && (
                    <div className="mt-2 rounded border border-amber-500/40 bg-amber-500/10 p-2 text-xs text-amber-200">
                      Verifier flagged: {turn.response.llm_meta.mismatches.join(" | ")}
                    </div>
                  )}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
