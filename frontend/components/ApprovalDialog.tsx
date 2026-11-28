"use client";

import { useEffect } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  History,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ApprovalRecord, ProposedAction } from "@/lib/types";

interface ApprovalDialogProps {
  open: boolean;
  action: ProposedAction | null;
  approvalPreview?: ApprovalRecord | null;
  dryRun: boolean;
  submitting: boolean;
  error?: string | null;
  onConfirm: (action: ProposedAction) => void;
  onCancel: () => void;
}

function formatFallbackDiff(action: ProposedAction): string {
  return [
    `# Target: ${action.target}`,
    `# Action: ${action.action_type}`,
    JSON.stringify(action.payload, null, 2),
  ].join("\n");
}

function getDiffLineTone(line: string): string {
  if (line.startsWith("--- ") || line.startsWith("+++ ") || line.startsWith("@@")) {
    return "text-zinc-400";
  }
  if (line.startsWith("+")) {
    return "bg-emerald-500/15 text-emerald-200";
  }
  if (line.startsWith("-")) {
    return "bg-rose-500/15 text-rose-200";
  }
  if (line.startsWith("#")) {
    return "text-indigo-300";
  }
  return "text-zinc-200";
}

function formatAuditTimestamp(iso: string): string {
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return iso;
  const datePart = new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(parsed);
  const timePart = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  }).format(parsed);
  return `${datePart} · ${timePart} IST`;
}

export function ApprovalDialog({
  open,
  action,
  approvalPreview,
  dryRun,
  submitting,
  error,
  onConfirm,
  onCancel,
}: ApprovalDialogProps) {
  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !submitting) {
        onCancel();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, submitting, onCancel]);

  if (!open || !action) return null;

  const diffPreview = approvalPreview?.diff_preview || formatFallbackDiff(action);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-dialog-title"
        className="w-full max-w-xl rounded-xl border border-zinc-700/80 bg-zinc-900 text-zinc-100 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-zinc-700/80 p-5">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-emerald-300" />
              <h2 id="approval-dialog-title" className="text-base font-semibold text-white">
                Human Approval Required
              </h2>
            </div>
            <p className="mt-1 text-xs text-zinc-300">
              Review the exact remediation diff before authorizing execution.
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            disabled={submitting}
            aria-label="Close approval dialog"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-col gap-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-700/80 bg-zinc-950/75 p-3">
            <div>
              <p className="text-xs font-medium text-zinc-400">Proposed Action</p>
              <p className="text-sm font-semibold text-white">{action.label}</p>
              <p className="mt-0.5 text-xs text-zinc-300">{action.description}</p>
            </div>
            <Badge variant={dryRun ? "info" : "warning"}>
              {dryRun ? "Dry-Run Preview" : "Live Patch"}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-300">
            <span className="font-medium text-zinc-400">Target:</span>
            <code className="rounded border border-zinc-700/80 bg-zinc-950 px-2 py-0.5 font-mono text-zinc-200">
              {action.target}
            </code>
          </div>

          <div>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Diff Preview
            </p>
            <pre className="max-h-60 overflow-auto rounded-lg border border-zinc-700/80 bg-zinc-950 p-2.5 font-mono text-xs leading-relaxed">
              {diffPreview.split("\n").map((line, idx) => (
                <div
                  key={`${idx}-${line.slice(0, 20)}`}
                  className={`rounded px-1.5 py-0.5 ${getDiffLineTone(line)}`}
                >
                  {line || " "}
                </div>
              ))}
            </pre>
          </div>

          <div
            className={`flex items-start gap-2 rounded-lg border px-3 py-2.5 text-xs ${
              dryRun
                ? "border-indigo-500/40 bg-indigo-500/10 text-indigo-200"
                : "border-amber-500/40 bg-amber-500/10 text-amber-200"
            }`}
          >
            {dryRun ? (
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-indigo-300" />
            ) : (
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            )}
            <span>
              {dryRun
                ? "Dry-Run Safety is ON: approving simulates and logs the patch without mutating files or Flagsmith."
                : "Live Patch Mode is ON: approving applies this remediation and records a permanent audit entry."}
            </span>
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" />
              <span>{error}</span>
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-zinc-700/80 px-5 py-4">
          <Button
            type="button"
            variant="outline"
            onClick={onCancel}
            disabled={submitting}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="approve"
            onClick={() => onConfirm(action)}
            disabled={submitting}
          >
            {submitting ? "Approving..." : "Confirm Approve"}
          </Button>
        </div>
      </div>
    </div>
  );
}

export function ApprovalAuditLog({
  entries,
  onClear,
}: {
  entries: ApprovalRecord[];
  onClear?: () => void;
}) {
  return (
    <section aria-labelledby="audit-log-heading">
      <Card>
        <CardHeader className="border-b border-slate-200 dark:border-zinc-800">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-indigo-600 dark:text-indigo-300" />
              <CardTitle id="audit-log-heading" className="text-slate-900 dark:text-white">
                Action & Approval Audit Log
              </CardTitle>
            </div>
            <div className="flex items-center gap-2">
              {entries.length > 0 && onClear && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={onClear}
                  className="h-7 px-2 text-xs text-slate-500 dark:text-zinc-400"
                >
                  Clear Log
                </Button>
              )}
              <Badge variant="neutral" className="shrink-0">
                {entries.length} {entries.length === 1 ? "entry" : "entries"}
              </Badge>
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-5">
          {entries.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-zinc-300">
              No human approvals recorded yet. Review a finding above and click Approve to preview or apply a remediation.
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {entries.map((entry, index) => {
                const isApplied = entry.status === "approved_applied";
                const timestamp = entry.decided_at ?? entry.created_at;
                return (
                  <div
                    key={`${entry.action_id}-${timestamp}-${index}`}
                    className="rounded-lg border border-slate-200 bg-slate-50/75 p-3.5 dark:border-zinc-700/80 dark:bg-zinc-950/80"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-300" />
                        <span className="text-sm font-semibold text-slate-900 dark:text-white">
                          {entry.action.label}
                        </span>
                        <Badge
                          variant={
                            isApplied
                              ? "ok"
                              : entry.status === "approved_dry_run"
                                ? "info"
                                : entry.status === "rejected"
                                  ? "blocker"
                                  : "neutral"
                          }
                        >
                          {entry.status}
                        </Badge>
                      </div>
                      <time
                        dateTime={timestamp}
                        title={timestamp}
                        className="font-mono text-xs text-slate-500 dark:text-zinc-300"
                      >
                        {formatAuditTimestamp(timestamp)}
                      </time>
                    </div>
                    <p className="mt-1.5 whitespace-pre-line text-xs leading-relaxed text-slate-700 dark:text-zinc-200">
                      {entry.audit_message.replace(/^\[[^\]]+\]\s*/gm, "")}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-zinc-400">
                      <span>Target:</span>
                      <code className="rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-slate-800 dark:border-zinc-700/80 dark:bg-zinc-900 dark:text-zinc-200">
                        {entry.action.target}
                      </code>
                      <span>·</span>
                      <span>{entry.dry_run ? "Dry-Run" : "Live Patch"}</span>
                      {entry.pr_url && (
                        <>
                          <span>·</span>
                          <a
                            href={entry.pr_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 font-medium text-indigo-600 underline-offset-4 hover:underline dark:text-indigo-300"
                          >
                            View Pull Request
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
