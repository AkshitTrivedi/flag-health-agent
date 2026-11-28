export type ToolMode = "prelaunch" | "results" | "stale";

export type Severity = "BLOCKER" | "WARNING" | "OK" | "INFO";

export type SourceMode = "fixture" | "flagsmith_live";

export type ApprovalStatus =
  | "pending"
  | "approved_dry_run"
  | "approved_applied"
  | "rejected";

export type ExperimentVerdict =
  | "SHIP"
  | "DO_NOT_SHIP"
  | "ROLLBACK"
  | "INVALID_SRM";

export type StaleFlagStatus =
  | "STALE_100_PCT"
  | "DEAD_UNREFERENCED"
  | "ACTIVE_EXPERIMENT"
  | "HEALTHY";

export interface HealthDependencies {
  flagsmith_configured: boolean;
  llm_configured: boolean;
  configured_providers?: string[];
}

export interface HealthPayload {
  status: string;
  service?: string;
  python_version?: string;
  dependencies?: HealthDependencies;
  primary_llm?: string;
}

export interface ProposedAction {
  action_id: string;
  action_type: string;
  label: string;
  description: string;
  target: string;
  payload: Record<string, unknown>;
  requires_human_approval: boolean;
}

export interface Finding {
  check_id: string;
  title: string;
  severity: Severity;
  message: string;
  doc_url: string;
  evidence_refs: string[];
  proposed_action?: ProposedAction | null;
}

export interface PreLaunchReport {
  experiment_name: string;
  feature_name: string;
  ready_to_launch: boolean;
  blocker_count: number;
  warning_count: number;
  ok_count: number;
  auto_started: boolean;
  findings: Finding[];
}

export interface ApprovalRecord {
  action_id: string;
  scene_id: string;
  action: ProposedAction;
  status: ApprovalStatus;
  dry_run: boolean;
  created_at: string;
  decided_at?: string | null;
  diff_preview: string;
  audit_message: string;
  executed: boolean;
  pr_url?: string | null;
}

export interface LLMMeta {
  provider: string;
  model: string;
  fallback_used: boolean;
  latency_ms: number;
  verified: boolean;
  mismatches: string[];
}

export interface PreLaunchResponse {
  scene_id: string;
  source_mode: SourceMode;
  report: PreLaunchReport;
  explanation: string;
  llm_meta: LLMMeta;
  approvals: ApprovalRecord[];
}

export interface ResultsReport {
  experiment_name: string;
  metric_name: string;
  verdict: ExperimentVerdict;
  safe_to_ship: boolean;
  control_n: number;
  treatment_n: number;
  lift_pct: number | null;
  ci_low_pct: number | null;
  ci_high_pct: number | null;
  chance_to_win_pct: number | null;
  srm_p_value: number | null;
  days_running: number;
  findings: Finding[];
}

export interface ResultsResponse {
  scene_id: string;
  source_mode: SourceMode;
  report: ResultsReport;
  explanation: string;
  llm_meta: LLMMeta;
}

export interface StaleFlagItem {
  flag_name: string;
  status: StaleFlagStatus;
  severity: Severity;
  age_days: number;
  rollout_percentage: number;
  code_refs: string[];
  reason: string;
  doc_url: string;
  proposed_action?: ProposedAction | null;
}

export interface StaleFlagsReport {
  total_flags: number;
  stale_count: number;
  dead_count: number;
  protected_count: number;
  healthy_count: number;
  items: StaleFlagItem[];
}

export interface StaleResponse {
  scene_id: string;
  source_mode: SourceMode;
  report: StaleFlagsReport;
  explanation: string;
  llm_meta: LLMMeta;
  approvals: ApprovalRecord[];
}

export interface AgentChatResponse {
  tool_used: string;
  tool_mode: ToolMode;
  scene_id: string;
  answer: string;
  llm_meta: LLMMeta;
  prelaunch_report?: PreLaunchReport;
  results_report?: ResultsReport;
  stale_report?: StaleFlagsReport;
  approvals?: ApprovalRecord[];
}

export interface DemoSceneOption {
  id: string;
  label: string;
  toolMode: ToolMode;
  description: string;
}

export const DEMO_SCENES: DemoSceneOption[] = [
  {
    id: "broken-signup",
    label: "Scene 1: Broken Signup Flow",
    toolMode: "prelaunch",
    description: "Event name typo + missing exposure call before launch",
  },
  {
    id: "identity-drift",
    label: "Scene 2: Python Identity Drift",
    toolMode: "prelaunch",
    description: "Exposure and conversion track mismatched identifiers",
  },
  {
    id: "clean-ready",
    label: "Scene 3: Clean Launch Ready",
    toolMode: "prelaunch",
    description: "All checks OK; human must still start experiment in Flagsmith",
  },
  {
    id: "results-inconclusive",
    label: "Scene 4a: Inconclusive Pricing Test",
    toolMode: "results",
    description: "95% credible interval crosses zero; win probability below 95%",
  },
  {
    id: "results-srm",
    label: "Scene 4b: Broken Split (SRM)",
    toolMode: "results",
    description: "Chi-square test detects Sample Ratio Mismatch",
  },
  {
    id: "stale-flags",
    label: "Scene 5: Stale Flag Inventory",
    toolMode: "stale",
    description: "100%-rolled-out & unreferenced flags vs protected active tests",
  },
  {
    id: "live-flagsmith-stale",
    label: "Live: Flagsmith Project #56885",
    toolMode: "stale",
    description: "Fetches real flags directly from your live Flagsmith Cloud project",
  },
];
