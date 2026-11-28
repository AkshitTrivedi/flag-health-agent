import { BarChart3, Info } from "lucide-react";
import { FindingRow, LLMMetaBadges } from "@/components/FindingsCard";
import { FormattedProse } from "@/lib/formatText";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  ApprovalRecord,
  ExperimentVerdict,
  LLMMeta,
  ProposedAction,
  ResultsReport,
  SourceMode,
} from "@/lib/types";

const VERDICT_VARIANT: Record<ExperimentVerdict, "ok" | "warning" | "blocker"> = {
  SHIP: "ok",
  DO_NOT_SHIP: "warning",
  ROLLBACK: "blocker",
  INVALID_SRM: "blocker",
};

function formatSignedPercent(value: number | null): string {
  if (value === null || Number.isNaN(value)) return "N/A";
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(1)}%`;
}

function formatInterval(low: number | null, high: number | null): string {
  if (low === null || high === null) return "N/A";
  return `${formatSignedPercent(low)} to ${formatSignedPercent(high)}`;
}

function formatPValue(value: number | null): string {
  if (value === null || Number.isNaN(value)) return "N/A";
  if (value < 0.001) return value.toFixed(4);
  return value.toFixed(3);
}

interface ResultsPanelProps {
  report: ResultsReport;
  explanation?: string;
  llmMeta?: LLMMeta;
  auditedAt?: string;
  sourceMode?: SourceMode;
  approvalsById?: Record<string, ApprovalRecord>;
  onSelectAction?: (action: ProposedAction, approval?: ApprovalRecord) => void;
}

export function ResultsPanel({
  report,
  explanation,
  llmMeta,
  auditedAt,
  sourceMode,
  approvalsById = {},
  onSelectAction,
}: ResultsPanelProps) {
  const stats = [
    {
      label: "Lift",
      value: formatSignedPercent(report.lift_pct),
    },
    {
      label: "95% Credible Interval",
      value: formatInterval(report.ci_low_pct, report.ci_high_pct),
    },
    {
      label: "Win Probability",
      value:
        report.chance_to_win_pct === null
          ? "N/A"
          : `${report.chance_to_win_pct.toFixed(1)}%`,
    },
    {
      label: "SRM p-value",
      value: formatPValue(report.srm_p_value),
    },
    {
      label: "Control (control_n)",
      value: report.control_n.toLocaleString("en-US"),
    },
    {
      label: "Treatment (treatment_n)",
      value: report.treatment_n.toLocaleString("en-US"),
    },
  ];

  return (
    <Card>
      <CardHeader className="border-b border-slate-200 dark:border-zinc-800">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <BarChart3 className="h-4 w-4 text-indigo-600 dark:text-indigo-300" />
              <CardTitle className="text-slate-900 dark:text-white">{report.experiment_name}</CardTitle>
              {sourceMode && (
                <Badge variant={sourceMode === "flagsmith_live" ? "ok" : "neutral"}>
                  {sourceMode === "flagsmith_live" ? "Flagsmith Live" : "Fixture Replay"}
                </Badge>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-600 dark:text-zinc-300">
              Metric:{" "}
              <code className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-slate-800 dark:border-zinc-700/80 dark:bg-zinc-950 dark:text-zinc-200">
                {report.metric_name}
              </code>{" "}
              · Running {report.days_running} {report.days_running === 1 ? "day" : "days"}
            </p>
          </div>

          <Badge variant={VERDICT_VARIANT[report.verdict]}>{report.verdict}</Badge>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-4 p-5">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="rounded-lg border border-slate-200 bg-slate-50/75 p-3.5 dark:border-zinc-800 dark:bg-zinc-950/75"
            >
              <p className="text-xs font-medium text-slate-500 dark:text-zinc-400">{stat.label}</p>
              <p className="mt-1 font-mono text-base font-semibold text-slate-900 dark:text-white">
                {stat.value}
              </p>
            </div>
          ))}
        </div>

        {(explanation || llmMeta) && (
          <div className="rounded-lg border border-slate-200 bg-slate-50/75 p-4 dark:border-zinc-800 dark:bg-zinc-950/75">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-zinc-300">
                <Info className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-300" />
                Results Interpretation
              </span>
              <LLMMetaBadges meta={llmMeta} auditedAt={auditedAt} />
            </div>
            {explanation && (
              <FormattedProse
                text={explanation}
                className="mt-2 text-sm leading-relaxed text-slate-700 dark:text-zinc-200"
              />
            )}
          </div>
        )}

        <div className="flex flex-col gap-3">
          {report.findings.map((finding) => (
            <FindingRow
              key={`${finding.check_id}-${finding.title}`}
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
