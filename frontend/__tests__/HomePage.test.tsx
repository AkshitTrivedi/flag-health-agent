import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";
import type {
  AgentChatResponse,
  HealthPayload,
  PreLaunchResponse,
  ResultsResponse,
  StaleResponse,
} from "@/lib/types";

const HEALTH_OK: HealthPayload = {
  status: "ok",
  service: "flag-health-agent",
  python_version: "3.13.2",
  dependencies: {
    flagsmith_configured: false,
    llm_configured: true,
    configured_providers: ["GROQ_API_KEY"],
  },
  primary_llm: "groq",
};

const SCENE_1_CHECK: PreLaunchResponse = {
  scene_id: "broken-signup",
  source_mode: "fixture",
  report: {
    experiment_name: "signup-button-test",
    feature_name: "signup_cta_variant",
    ready_to_launch: false,
    blocker_count: 2,
    warning_count: 1,
    ok_count: 1,
    auto_started: false,
    findings: [
      {
        check_id: "C1",
        title: "Event name mismatch",
        severity: "BLOCKER",
        message:
          "Metric expects 'signup_completed' but code sends 'signup_complete' at src/signup.ts:42.",
        doc_url: "https://docs.flagsmith.com/experimentation/metrics",
        evidence_refs: ["src/signup.ts:42"],
        proposed_action: {
          action_id: "c1-rename-42",
          action_type: "replace_event_name",
          label: "Rename 'signup_complete' -> 'signup_completed'",
          description: "Update trackEvent string to match Flagsmith metric.",
          target: "src/signup.ts",
          payload: { line: 42, old_event: "signup_complete", new_event: "signup_completed" },
          requires_human_approval: true,
        },
      },
      {
        check_id: "C2",
        title: "Missing exposure call",
        severity: "BLOCKER",
        message: "Plain flag read used without getExperimentFlag/useExperiment at src/Button.tsx:18.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: ["src/Button.tsx:18"],
        proposed_action: {
          action_id: "c2-add-exposure-18",
          action_type: "add_exposure_call",
          label: "Switch to getExperimentFlag('signup_cta_variant')",
          description: "Record $flag_exposure where the variation renders.",
          target: "src/Button.tsx",
          payload: { line: 18 },
          requires_human_approval: true,
        },
      },
      {
        check_id: "C4",
        title: "Hypothesis missing timeframe",
        severity: "WARNING",
        message: "Hypothesis lacks an evaluation timeframe.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: [],
        proposed_action: null,
      },
      {
        check_id: "C3",
        title: "Identity consistency verified",
        severity: "OK",
        message: "Same user identifier used across flag read and event tracking.",
        doc_url: "https://docs.flagsmith.com/experimentation/troubleshooting",
        evidence_refs: ["src/signup.ts:12"],
        proposed_action: null,
      },
    ],
  },
  explanation: "Found 2 blockers in signup-button-test before launch.",
  llm_meta: {
    provider: "groq",
    model: "qwen/qwen3.8-27b",
    fallback_used: false,
    latency_ms: 142,
    verified: true,
    mismatches: [],
  },
  approvals: [
    {
      action_id: "c1-rename-42",
      scene_id: "broken-signup",
      action: {
        action_id: "c1-rename-42",
        action_type: "replace_event_name",
        label: "Rename 'signup_complete' -> 'signup_completed'",
        description: "Update trackEvent string to match Flagsmith metric.",
        target: "src/signup.ts",
        payload: { line: 42 },
        requires_human_approval: true,
      },
      status: "pending",
      dry_run: true,
      created_at: "2026-11-27T17:00:00Z",
      decided_at: null,
      diff_preview:
        "- flagsmith.trackEvent(\"signup_complete\")\n+ flagsmith.trackEvent(\"signup_completed\")",
      audit_message: "Pending human approval",
      executed: false,
    },
  ],
};

const SCENE_3_CLEAN: PreLaunchResponse = {
  scene_id: "clean-ready",
  source_mode: "fixture",
  report: {
    experiment_name: "checkout-express-test",
    feature_name: "express_checkout_flow",
    ready_to_launch: true,
    blocker_count: 0,
    warning_count: 0,
    ok_count: 6,
    auto_started: false,
    findings: [
      {
        check_id: "C1",
        title: "Metric event name matches code",
        severity: "OK",
        message: "Event 'checkout_completed' matches Flagsmith metric.",
        doc_url: "https://docs.flagsmith.com/experimentation/metrics",
        evidence_refs: ["src/checkout.ts:31"],
        proposed_action: null,
      },
    ],
  },
  explanation: "All pre-launch checks passed. Ready for a human to start in Flagsmith.",
  llm_meta: {
    provider: "template",
    model: "deterministic-fallback",
    fallback_used: true,
    latency_ms: 2,
    verified: true,
    mismatches: [],
  },
  approvals: [],
};

const SCENE_4_RESULTS: ResultsResponse = {
  scene_id: "results-inconclusive",
  source_mode: "fixture",
  report: {
    experiment_name: "pricing-banner-test",
    metric_name: "plan_upgraded",
    verdict: "DO_NOT_SHIP",
    safe_to_ship: false,
    control_n: 4200,
    treatment_n: 4180,
    lift_pct: 11.0,
    ci_low_pct: -3.0,
    ci_high_pct: 14.0,
    chance_to_win_pct: 78.4,
    srm_p_value: 0.842,
    days_running: 5,
    findings: [
      {
        check_id: "R1",
        title: "Sample size floor met",
        severity: "OK",
        message: "Both arms exceed 50 identities per arm.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: [],
      },
      {
        check_id: "R2",
        title: "Win probability inconclusive",
        severity: "WARNING",
        message: "Chance to win is 78.4% (between 5% and 95%). Do not ship yet.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: [],
      },
      {
        check_id: "R3",
        title: "95% credible interval crosses zero",
        severity: "WARNING",
        message: "Credible interval -3.0% to +14.0% includes negative impact.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: [],
      },
      {
        check_id: "R4",
        title: "Traffic split balanced (no SRM)",
        severity: "OK",
        message: "Chi-square SRM p-value = 0.842 indicates healthy 50/50 split.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        evidence_refs: [],
      },
    ],
  },
  explanation: "Variant lift is +11.0%, but CI crosses zero (-3.0% to +14.0%). Do not ship.",
  llm_meta: {
    provider: "groq",
    model: "qwen/qwen3.8-27b",
    fallback_used: false,
    latency_ms: 118,
    verified: true,
    mismatches: [],
  },
};

const SCENE_5_STALE: StaleResponse = {
  scene_id: "stale-flags",
  source_mode: "fixture",
  report: {
    total_flags: 4,
    stale_count: 1,
    dead_count: 1,
    protected_count: 1,
    healthy_count: 1,
    items: [
      {
        flag_name: "legacy_promo_banner",
        status: "STALE_100_PCT",
        severity: "WARNING",
        age_days: 64,
        rollout_percentage: 100,
        code_refs: ["src/Banner.tsx:9"],
        reason: "Rolled out to 100% for 64 days; safe to retire.",
        doc_url: "https://docs.flagsmith.com/basic-features/managing-features",
        proposed_action: {
          action_id: "stale-archive-legacy-promo",
          action_type: "archive_flag",
          label: "Archive 'legacy_promo_banner'",
          description: "Archive 100%-rolled-out flag after removing code references.",
          target: "legacy_promo_banner",
          payload: { flag_name: "legacy_promo_banner" },
          requires_human_approval: true,
        },
      },
      {
        flag_name: "old_onboarding_tooltip",
        status: "DEAD_UNREFERENCED",
        severity: "BLOCKER",
        age_days: 92,
        rollout_percentage: 0,
        code_refs: [],
        reason: "Zero references found in codebase.",
        doc_url: "https://docs.flagsmith.com/basic-features/managing-features",
        proposed_action: {
          action_id: "stale-archive-tooltip",
          action_type: "archive_flag",
          label: "Archive 'old_onboarding_tooltip'",
          description: "Archive dead flag with 0 code references.",
          target: "old_onboarding_tooltip",
          payload: { flag_name: "old_onboarding_tooltip" },
          requires_human_approval: true,
        },
      },
      {
        flag_name: "signup_cta_variant",
        status: "ACTIVE_EXPERIMENT",
        severity: "INFO",
        age_days: 3,
        rollout_percentage: 50,
        code_refs: ["src/Button.tsx:18", "src/signup.ts:42"],
        reason: "Linked to active multivariate experiment; protected from cleanup.",
        doc_url: "https://docs.flagsmith.com/experimentation",
        proposed_action: null,
      },
      {
        flag_name: "dark_mode_v2",
        status: "HEALTHY",
        severity: "OK",
        age_days: 12,
        rollout_percentage: 25,
        code_refs: ["src/ThemeToggle.tsx:14"],
        reason: "Active progressive rollout in healthy state.",
        doc_url: "https://docs.flagsmith.com/basic-features/managing-features",
        proposed_action: null,
      },
    ],
  },
  explanation: "Found 2 cleanable flags and 1 protected active experiment flag.",
  llm_meta: {
    provider: "groq",
    model: "qwen/qwen3.8-27b",
    fallback_used: false,
    latency_ms: 95,
    verified: true,
    mismatches: [],
  },
  approvals: [],
};

function createFetchMock() {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const body = init?.body ? JSON.parse(String(init.body)) : {};

    if (url.endsWith("/svc/api/health")) {
      return new Response(JSON.stringify(HEALTH_OK), { status: 200 });
    }
    if (url.endsWith("/svc/api/check")) {
      const payload = body.scene_id === "clean-ready" ? SCENE_3_CLEAN : SCENE_1_CHECK;
      return new Response(JSON.stringify(payload), { status: 200 });
    }
    if (url.endsWith("/svc/api/results")) {
      return new Response(JSON.stringify(SCENE_4_RESULTS), { status: 200 });
    }
    if (url.endsWith("/svc/api/stale")) {
      return new Response(JSON.stringify(SCENE_5_STALE), { status: 200 });
    }
    if (url.endsWith("/svc/api/agent/chat")) {
      const chatPayload: AgentChatResponse = {
        tool_used: "results_reader",
        tool_mode: "results",
        scene_id: "results-inconclusive",
        answer:
          "pricing-banner-test has +11.0% lift, 78.4% win probability, and a -3.0% to +14.0% interval. Verdict: DO_NOT_SHIP.",
        llm_meta: {
          provider: "groq",
          model: "qwen/qwen3.8-27b",
          fallback_used: false,
          latency_ms: 130,
          verified: true,
          mismatches: [],
        },
        results_report: SCENE_4_RESULTS.report,
      };
      return new Response(JSON.stringify(chatPayload), { status: 200 });
    }
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
  });
}

describe("Flag Health Agent Dashboard UI", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("renders title, design principle, header controls, sidebar buttons, and auto-loads Scene 1", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);

    expect(screen.getByRole("heading", { name: /Flag Health Agent/i })).toBeInTheDocument();
    expect(
      screen.getByText(/The model explains\. Code decides\. A human acts\./i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Pre-launch Check/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Post-launch Results/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Stale Flags$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Dry-Run Safety ON/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/API Online \(Python 3\.13\.2\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Flagsmith Fixture Mode/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/READY TO LAUNCH: NO \(2 blockers\)/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Run Audit/i })).toBeInTheDocument();
    expect(screen.getByText("src/signup.ts:42")).toBeInTheDocument();
    expect(screen.getByText("src/Button.tsx:18")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Flagsmith Docs/i }).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByRole("button", { name: /^Approve$/i })).toHaveLength(2);
  });

  it("switches Demo Scene to Scene 3 Clean Launch Ready and shows YES with auto_started: false", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);

    await waitFor(() => {
      expect(screen.getByText(/READY TO LAUNCH: NO/i)).toBeInTheDocument();
    });

    const select = screen.getByLabelText(/Demo Scene/i);
    fireEvent.change(select, { target: { value: "clean-ready" } });

    await waitFor(() => {
      expect(
        screen.getByText(
          /READY TO LAUNCH: YES \(Human must still start experiment in Flagsmith — auto_started: false\)/i
        )
      ).toBeInTheDocument();
    });
  });

  it("switches to Post-launch Results and renders verdict, stats, and R1-R4 findings", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByText(/Pre-launch Check: signup-button-test/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Post-launch Results/i }));

    await waitFor(() => {
      expect(screen.getByText("DO_NOT_SHIP")).toBeInTheDocument();
    });
    expect(screen.getByText("pricing-banner-test")).toBeInTheDocument();
    expect(screen.getAllByText(/\+11\.0%/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/-3\.0% to \+14\.0%/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/78\.4%/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/0\.842/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/4,200/i)).toBeInTheDocument();
    expect(screen.getByText(/4,180/i)).toBeInTheDocument();
    expect(screen.getByText("R1")).toBeInTheDocument();
    expect(screen.getByText("R4")).toBeInTheDocument();
  });

  it("switches to Stale Flags and protects ACTIVE_EXPERIMENT flags from cleanup approval", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByText(/Pre-launch Check: signup-button-test/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Stale Flags$/i }));

    await waitFor(() => {
      expect(screen.getByText("STALE_100_PCT")).toBeInTheDocument();
    });
    expect(screen.getByText("DEAD_UNREFERENCED")).toBeInTheDocument();
    expect(screen.getByText("ACTIVE_EXPERIMENT")).toBeInTheDocument();
    expect(screen.getByText("HEALTHY")).toBeInTheDocument();
    expect(screen.getByText("64d")).toBeInTheDocument();
    expect(screen.getByText("100%")).toBeInTheDocument();

    const activeRow = screen.getByText("signup_cta_variant").closest("tr");
    expect(activeRow).not.toBeNull();
    expect(within(activeRow!).queryByRole("button", { name: /^Approve$/i })).toBeNull();
    expect(within(activeRow!).getByText("Protected")).toBeInTheDocument();

    const staleRow = screen.getByText("legacy_promo_banner").closest("tr");
    expect(staleRow).not.toBeNull();
    expect(within(staleRow!).getByRole("button", { name: /^Approve$/i })).toBeEnabled();
  });

  it("submits ChatPanel query, displays provider/model + Verified badge, and syncs active report", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByText(/Pre-launch Check: signup-button-test/i)).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Are pricing-banner results safe to ship\?/i })
    );

    await waitFor(() => {
      expect(screen.getByText(/results_reader/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/groq\/qwen\/qwen3\.8-27b/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/130ms/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/^Verified$/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("DO_NOT_SHIP")).toBeInTheDocument();
  });

  it("handles API offline gracefully without throwing unhandled errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new Error("ECONNREFUSED"))
    );

    render(<Home />);

    await waitFor(() => {
      expect(screen.getByText(/API Offline/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Backend check unavailable/i)).toBeInTheDocument();
  });
});
