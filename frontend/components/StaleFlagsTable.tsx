import { ExternalLink, Info, Shield, Trash2 } from "lucide-react";
import { LLMMetaBadges } from "@/components/FindingsCard";
import { FormattedProse } from "@/lib/formatText";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  ApprovalRecord,
  LLMMeta,
  ProposedAction,
  SourceMode,
  StaleFlagStatus,
  StaleFlagsReport,
} from "@/lib/types";

const STATUS_VARIANT: Record<StaleFlagStatus, "warning" | "blocker" | "info" | "ok"> = {
  STALE_100_PCT: "warning",
  DEAD_UNREFERENCED: "blocker",
  ACTIVE_EXPERIMENT: "info",
  HEALTHY: "ok",
};

interface StaleFlagsTableProps {
  report: StaleFlagsReport;
  explanation?: string;
  llmMeta?: LLMMeta;
  auditedAt?: string;
  sourceMode?: SourceMode;
  approvalsById?: Record<string, ApprovalRecord>;
  onSelectAction: (action: ProposedAction, approval?: ApprovalRecord) => void;
}

export function StaleFlagsTable({
  report,
  explanation,
  llmMeta,
  auditedAt,
  sourceMode,
  approvalsById = {},
  onSelectAction,
}: StaleFlagsTableProps) {
  return (
    <Card>
      <CardHeader className="border-b border-slate-200 dark:border-zinc-800">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <Trash2 className="h-4 w-4 text-indigo-600 dark:text-indigo-300" />
            <CardTitle className="text-slate-900 dark:text-white">Stale Flag Inventory</CardTitle>
            {sourceMode && (
              <Badge variant={sourceMode === "flagsmith_live" ? "ok" : "neutral"}>
                {sourceMode === "flagsmith_live" ? "Flagsmith Live" : "Fixture Replay"}
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">{report.total_flags} Total</Badge>
            <Badge variant="warning">{report.stale_count} Stale 100%</Badge>
            <Badge variant="blocker">{report.dead_count} Dead</Badge>
            <Badge variant="info">{report.protected_count} Protected</Badge>
            <Badge variant="ok">{report.healthy_count} Healthy</Badge>
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-4 p-5">
        {(explanation || llmMeta) && (
          <div className="rounded-lg border border-slate-200 bg-slate-50/75 p-4 dark:border-zinc-800 dark:bg-zinc-950/75">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-zinc-300">
                <Info className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-300" />
                Cleanup Assessment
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

        <div className="rounded-lg border border-slate-200 dark:border-zinc-800 md:overflow-x-auto">
          <table className="block w-full text-left text-sm md:table md:table-auto md:border-collapse">
            <thead className="hidden md:table-header-group">
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
                <th className="px-3.5 py-3">Flag</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-3 py-3 text-right">Age</th>
                <th className="px-3 py-3 text-right">Rollout</th>
                <th className="px-3 py-3">Code Refs</th>
                <th className="px-3.5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="block divide-y divide-slate-200 bg-white dark:divide-zinc-800 dark:bg-zinc-950/40 md:table-row-group">
              {report.items.map((item) => {
                const isProtected = item.status === "ACTIVE_EXPERIMENT";
                const action = !isProtected ? item.proposed_action : null;
                const approvalRecord = action
                  ? approvalsById[action.action_id]
                  : undefined;
                const isApplied = approvalRecord?.status === "approved_applied";
                const hasRecordedStatus =
                  approvalRecord && approvalRecord.status !== "pending";

                return (
                  <tr
                    key={item.flag_name}
                    className="flex flex-col gap-2.5 p-4 hover:bg-slate-50 dark:hover:bg-zinc-900/50 md:table-row md:p-0 md:align-top"
                  >
                    <td className="block md:table-cell md:min-w-[200px] md:max-w-[280px] md:px-3.5 md:py-3.5">
                      <div className="break-words font-mono text-xs font-semibold text-slate-900 dark:text-white">
                        {item.flag_name}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-zinc-300">
                        {item.reason}
                      </p>
                      <a
                        href={item.doc_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1.5 inline-flex items-center gap-1 text-xs text-indigo-600 underline-offset-4 hover:text-indigo-500 hover:underline dark:text-indigo-300 dark:hover:text-indigo-200"
                      >
                        Flagsmith Docs
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>

                    <td className="flex items-center justify-between gap-2 md:table-cell md:px-3 md:py-3.5 md:whitespace-nowrap">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400 md:hidden">
                        Status
                      </span>
                      <Badge variant={STATUS_VARIANT[item.status]}>{item.status}</Badge>
                    </td>

                    <td className="flex items-center justify-between gap-2 font-mono text-xs text-slate-700 dark:text-zinc-200 tabular-nums md:table-cell md:px-3 md:py-3.5 md:text-right md:whitespace-nowrap">
                      <span className="font-sans text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400 md:hidden">
                        Age
                      </span>
                      <span>{item.age_days}d</span>
                    </td>

                    <td className="flex items-center justify-between gap-2 font-mono text-xs text-slate-700 dark:text-zinc-200 tabular-nums md:table-cell md:px-3 md:py-3.5 md:text-right md:whitespace-nowrap">
                      <span className="font-sans text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400 md:hidden">
                        Rollout
                      </span>
                      <span>{item.rollout_percentage}%</span>
                    </td>

                    <td className="block md:table-cell md:max-w-[240px] md:px-3 md:py-3.5">
                      <div className="flex items-center justify-between gap-2 md:block">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400 md:hidden">
                          Code Refs
                        </span>
                        <div className="font-mono text-xs text-slate-700 dark:text-zinc-200 whitespace-nowrap">
                          {item.code_refs.length}{" "}
                          {item.code_refs.length === 1 ? "ref" : "refs"}
                        </div>
                      </div>
                      {item.code_refs.length > 0 && (
                        <div className="mt-1.5 flex flex-col gap-1">
                          {item.code_refs.slice(0, 2).map((ref) => (
                            <code
                              key={ref}
                              title={ref}
                              className="block max-w-full rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] leading-snug text-slate-700 dark:border-zinc-700/80 dark:bg-zinc-900 dark:text-zinc-300"
                            >
                              {ref.replace(/\//g, "/\u200b")}
                            </code>
                          ))}
                        </div>
                      )}
                    </td>

                    <td className="flex items-center justify-between gap-2 border-t border-slate-200 pt-2.5 dark:border-zinc-800/70 md:table-cell md:border-t-0 md:px-3.5 md:py-3.5 md:pt-3.5 md:text-right md:whitespace-nowrap">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400 md:hidden">
                        Action
                      </span>
                      {isProtected ? (
                        <Badge variant="info">
                          <Shield className="h-3 w-3" />
                          Protected
                        </Badge>
                      ) : action ? (
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5 md:flex-col md:items-end">
                          <Button
                            type="button"
                            variant={hasRecordedStatus && !isApplied ? "secondary" : "approve"}
                            size="sm"
                            disabled={isApplied}
                            onClick={() => onSelectAction(action, approvalRecord)}
                          >
                            Approve
                          </Button>
                          {hasRecordedStatus && (
                            <Badge variant={isApplied ? "ok" : "info"}>
                              {approvalRecord.status}
                            </Badge>
                          )}
                        </div>
                      ) : (
                        <span className="text-xs text-zinc-400">No action</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
