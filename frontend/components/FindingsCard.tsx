import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Info,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { FormattedProse } from "@/lib/formatText";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  ApprovalRecord,
  Finding,
  LLMMeta,
  PreLaunchReport,
  ProposedAction,
  Severity,
  SourceMode,
} from "@/lib/types";

const SEVERITY_VARIANT: Record<Severity, "blocker" | "warning" | "ok" | "info"> = {
  BLOCKER: "blocker",
  WARNING: "warning",
  OK: "ok",
  INFO: "info",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <Badge variant={SEVERITY_VARIANT[severity]}>{severity}</Badge>;
}

export function LLMMetaBadges({ meta }: { meta?: LLMMeta }) {
  if (!meta) return null;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant="neutral">
        <Sparkles className="h-3 w-3" />
        {meta.provider}/{meta.model} · {meta.latency_ms}ms
      </Badge>
      {meta.fallback_used && <Badge variant="warning">Deterministic Fallback</Badge>}
      {meta.verified ? (
        <Badge variant="ok">Verified</Badge>
      ) : (
        <Badge variant="warning">
          Unverified ({meta.mismatches.length}{" "}
          {meta.mismatches.length === 1 ? "mismatch" : "mismatches"})
        </Badge>
      )}
    </div>
  );
}

interface FindingRowProps {
  finding: Finding;
  approvalRecord?: ApprovalRecord;
  onSelectAction?: (action: ProposedAction, approval?: ApprovalRecord) => void;
}

export function FindingRow({
  finding,
  approvalRecord,
  onSelectAction,
}: FindingRowProps) {
  const action = finding.proposed_action;
  const isApplied = approvalRecord?.status === "approved_applied";
  const hasRecordedStatus =
    approvalRecord && approvalRecord.status !== "pending";

  return (
    <div className="rounded-lg border border-zinc-700/80 bg-zinc-950/80 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded border border-zinc-700/80 bg-zinc-900 px-2 py-0.5 font-mono text-xs font-semibold text-zinc-200">
            {finding.check_id}
          </span>
          <SeverityBadge severity={finding.severity} />
          <h4 className="text-sm font-semibold text-white">{finding.title}</h4>
        </div>

        <a
          href={finding.doc_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-300 underline-offset-4 hover:text-indigo-200 hover:underline"
        >
          Flagsmith Docs
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      <p className="mt-2 text-sm leading-relaxed text-zinc-200">{finding.message}</p>

      {finding.evidence_refs.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-zinc-400">Evidence:</span>
          {finding.evidence_refs.map((ref) => (
            <code
              key={ref}
              className="rounded border border-zinc-700/80 bg-zinc-900 px-2 py-0.5 font-mono text-xs text-zinc-200"
            >
              {ref}
            </code>
          ))}
        </div>
      )}

      {action && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-zinc-700/80 bg-zinc-900/70 px-3 py-2.5">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold text-zinc-100">{action.label}</p>
            <p className="text-xs text-zinc-300">{action.description}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {hasRecordedStatus && (
              <Badge variant={isApplied ? "ok" : "info"}>
                {approvalRecord.status}
              </Badge>
            )}
            {onSelectAction && (
              <Button
                type="button"
                variant={hasRecordedStatus && !isApplied ? "secondary" : "approve"}
                size="sm"
                disabled={isApplied}
                onClick={() => onSelectAction(action, approvalRecord)}
              >
                Approve
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

interface FindingsCardProps {
  report: PreLaunchReport;
  explanation?: string;
  llmMeta?: LLMMeta;
  sourceMode?: SourceMode;
  approvalsById?: Record<string, ApprovalRecord>;
  onSelectAction: (action: ProposedAction, approval?: ApprovalRecord) => void;
}

export function FindingsCard({
  report,
  explanation,
  llmMeta,
  sourceMode,
  approvalsById = {},
  onSelectAction,
}: FindingsCardProps) {
  const blockerLabel = report.blocker_count === 1 ? "blocker" : "blockers";
  const readinessText = report.ready_to_launch
    ? `READY TO LAUNCH: YES (Human must still start experiment in Flagsmith — auto_started: ${String(
        report.auto_started
      )})`
    : `READY TO LAUNCH: NO (${report.blocker_count} ${blockerLabel})`;

  return (
    <Card className="border-zinc-700/80">
      <CardHeader className="border-b border-zinc-700/80">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <CardTitle className="text-white">
                Pre-launch Check: {report.experiment_name}
              </CardTitle>
              {sourceMode && (
                <Badge variant={sourceMode === "flagsmith_live" ? "ok" : "neutral"}>
                  {sourceMode === "flagsmith_live" ? "Flagsmith Live" : "Fixture Replay"}
                </Badge>
              )}
            </div>
            <p className="mt-1 text-xs text-zinc-300">
              Feature flag:{" "}
              <code className="rounded border border-zinc-700/80 bg-zinc-950 px-1.5 py-0.5 font-mono text-zinc-200">
                {report.feature_name}
              </code>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={report.blocker_count > 0 ? "blocker" : "neutral"}>
              <XCircle className="h-3.5 w-3.5" />
              {report.blocker_count} Blocker{report.blocker_count === 1 ? "" : "s"}
            </Badge>
            <Badge variant={report.warning_count > 0 ? "warning" : "neutral"}>
              <AlertTriangle className="h-3.5 w-3.5" />
              {report.warning_count} Warning{report.warning_count === 1 ? "" : "s"}
            </Badge>
            <Badge variant="ok">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {report.ok_count} OK
            </Badge>
          </div>
        </div>

        <div
          className={`mt-3 flex items-center gap-2 rounded-lg border px-3.5 py-2.5 text-sm font-semibold ${
            report.ready_to_launch
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
          }`}
        >
          {report.ready_to_launch ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" />
          ) : (
            <ShieldAlert className="h-4 w-4 shrink-0 text-rose-300" />
          )}
          <span>{readinessText}</span>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-4 pt-5">
        {(explanation || llmMeta) && (
          <div className="rounded-lg border border-zinc-700/80 bg-zinc-950/75 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                <Info className="h-3.5 w-3.5 text-indigo-300" />
                Agent Summary
              </span>
              <LLMMetaBadges meta={llmMeta} />
            </div>
            {explanation && (
              <FormattedProse
                text={explanation}
                className="mt-2 text-sm leading-relaxed text-zinc-200"
              />
            )}
          </div>
        )}

        <div className="flex flex-col gap-3">
          {report.findings.map((finding) => (
            <FindingRow
              key={`${finding.check_id}-${finding.title}-${finding.evidence_refs.join(",")}`}
              finding={finding}
              approvalRecord={
                finding.proposed_action
                  ? approvalsById[finding.proposed_action.action_id]
                  : undefined
              }
              onSelectAction={onSelectAction}
            />
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
