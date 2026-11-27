import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";
import type {
  ApprovalRecord,
  HealthPayload,
  PreLaunchResponse,
  StaleResponse,
} from "@/lib/types";

const HEALTH_OK: HealthPayload = {
  status: "ok",
  python_version: "3.13.2",
  dependencies: {
    flagsmith_configured: true,
    llm_configured: true,
    configured_providers: ["GROQ_API_KEY"],
  },
  primary_llm: "groq",
};

const PRELAUNCH_FIXTURE: PreLaunchResponse = {
  scene_id: "broken-signup",
  source_mode: "flagsmith_live",
  report: {
    experiment_name: "signup-button-test",
    feature_name: "signup_cta_variant",
    ready_to_launch: false,
    blocker_count: 1,
    warning_count: 0,
    ok_count: 1,
    auto_started: false,
    findings: [
      {
        check_id: "C1",
        title: "Event name mismatch",
        severity: "BLOCKER",
        message: "Metric expects 'signup_completed' but code sends 'signup_complete'.",
        doc_url: "https://docs.flagsmith.com/experimentation/metrics",
        evidence_refs: ["src/signup.ts:42"],
        proposed_action: {
          action_id: "c1-rename-42",
          action_type: "replace_event_name",
          label: "Rename 'signup_complete' -> 'signup_completed'",
          description: "Update trackEvent event string to match metric.",
          target: "src/signup.ts",
          payload: { line: 42, old_event: "signup_complete", new_event: "signup_completed" },
          requires_human_approval: true,
        },
      },
    ],
  },
  explanation: "Metric event typo blocks experiment conversion tracking.",
  llm_meta: {
    provider: "groq",
    model: "qwen/qwen3.8-27b",
    fallback_used: false,
    latency_ms: 90,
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
        description: "Update trackEvent event string to match metric.",
        target: "src/signup.ts",
        payload: { line: 42 },
        requires_human_approval: true,
      },
      status: "pending",
      dry_run: true,
      created_at: "2026-11-27T17:10:00Z",
      decided_at: null,
      diff_preview:
        '- flagsmith.trackEvent("signup_complete")\n+ flagsmith.trackEvent("signup_completed")',
      audit_message: "Pending approval",
      executed: false,
    },
  ],
};

const STALE_FIXTURE: StaleResponse = {
  scene_id: "stale-flags",
  source_mode: "fixture",
  report: {
    total_flags: 1,
    stale_count: 1,
    dead_count: 0,
    protected_count: 0,
    healthy_count: 0,
    items: [
      {
        flag_name: "legacy_promo_banner",
        status: "STALE_100_PCT",
        severity: "WARNING",
        age_days: 60,
        rollout_percentage: 100,
        code_refs: ["src/Banner.tsx:9"],
        reason: "100% rolled out for 60 days.",
        doc_url: "https://docs.flagsmith.com/basic-features/managing-features",
        proposed_action: {
          action_id: "stale-archive-legacy",
          action_type: "archive_flag",
          label: "Archive 'legacy_promo_banner'",
          description: "Archive flag in Flagsmith after cleanup.",
          target: "legacy_promo_banner",
          payload: { flag_name: "legacy_promo_banner" },
          requires_human_approval: true,
        },
      },
    ],
  },
  explanation: "1 stale flag ready for cleanup approval.",
  llm_meta: {
    provider: "groq",
    model: "qwen/qwen3.8-27b",
    fallback_used: false,
    latency_ms: 88,
    verified: true,
    mismatches: [],
  },
  approvals: [
    {
      action_id: "stale-archive-legacy",
      scene_id: "stale-flags",
      action: {
        action_id: "stale-archive-legacy",
        action_type: "archive_flag",
        label: "Archive 'legacy_promo_banner'",
        description: "Archive flag in Flagsmith after cleanup.",
        target: "legacy_promo_banner",
        payload: { flag_name: "legacy_promo_banner" },
        requires_human_approval: true,
      },
      status: "pending",
      dry_run: true,
      created_at: "2026-11-27T17:12:00Z",
      decided_at: null,
      diff_preview: "- is_archived: false\n+ is_archived: true",
      audit_message: "Pending approval",
      executed: false,
    },
  ],
};

describe("Human Approval Dialog & Audit Log Flow", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("opens ApprovalDialog with diff_preview and cancels cleanly without POST /svc/api/approve", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.endsWith("/svc/api/health")) {
        return new Response(JSON.stringify(HEALTH_OK), { status: 200 });
      }
      if (url.endsWith("/svc/api/check")) {
        return new Response(JSON.stringify(PRELAUNCH_FIXTURE), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Approve$/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/Rename 'signup_complete' -> 'signup_completed'/i)).toBeInTheDocument();
    expect(within(dialog).getByText("src/signup.ts")).toBeInTheDocument();
    expect(within(dialog).getByText(/Dry-Run Preview/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/\+ flagsmith\.trackEvent\("signup_completed"\)/)).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: /Cancel/i }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => url.toString().includes("/svc/api/approve"))
    ).toBe(false);
  });

  it("confirms Approve in Dry-Run Safety ON mode and appends approved_dry_run to Action & Approval Audit Log", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input.toString();
      if (url.endsWith("/svc/api/health")) {
        return new Response(JSON.stringify(HEALTH_OK), { status: 200 });
      }
      if (url.endsWith("/svc/api/check")) {
        return new Response(JSON.stringify(PRELAUNCH_FIXTURE), { status: 200 });
      }
      if (url.endsWith("/svc/api/approve/c1-rename-42")) {
        const parsed = JSON.parse(String(init?.body ?? "{}"));
        const approved: ApprovalRecord = {
          ...PRELAUNCH_FIXTURE.approvals[0],
          status: parsed.dry_run ? "approved_dry_run" : "approved_applied",
          dry_run: Boolean(parsed.dry_run),
          decided_at: "2026-11-27T17:15:00Z",
          audit_message: parsed.dry_run
            ? "Dry-run validated patch for src/signup.ts without mutating disk."
            : "Applied patch to src/signup.ts.",
          executed: !parsed.dry_run,
        };
        return new Response(JSON.stringify(approved), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Approve$/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /Confirm Approve/i }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    const approveCall = fetchMock.mock.calls.find(([url]) =>
      url.toString().includes("/svc/api/approve/c1-rename-42")
    );
    expect(approveCall).toBeDefined();
    expect(JSON.parse(String(approveCall?.[1]?.body))).toEqual({ dry_run: true });

    const auditHeading = screen.getByRole("heading", {
      name: /Action & Approval Audit Log/i,
    });
    const auditSection = auditHeading.closest("section") ?? auditHeading.parentElement!.parentElement!;
    expect(within(auditSection).getAllByText("approved_dry_run").length).toBeGreaterThanOrEqual(1);
    expect(
      within(auditSection).getByText(
        /Dry-run validated patch for src\/signup\.ts without mutating disk\./i
      )
    ).toBeInTheDocument();
    expect(within(auditSection).getByText(/2026-11-27T17:15:00Z|Nov 27/i)).toBeInTheDocument();
  });

  it("toggles Live Patch Mode, confirms Approve with dry_run: false, and records approved_applied", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input.toString();
      if (url.endsWith("/svc/api/health")) {
        return new Response(JSON.stringify(HEALTH_OK), { status: 200 });
      }
      if (url.endsWith("/svc/api/check")) {
        return new Response(JSON.stringify(PRELAUNCH_FIXTURE), { status: 200 });
      }
      if (url.endsWith("/svc/api/approve/c1-rename-42")) {
        const parsed = JSON.parse(String(init?.body ?? "{}"));
        const approved: ApprovalRecord = {
          ...PRELAUNCH_FIXTURE.approvals[0],
          status: parsed.dry_run ? "approved_dry_run" : "approved_applied",
          dry_run: Boolean(parsed.dry_run),
          decided_at: "2026-11-27T17:16:00Z",
          audit_message: "Applied patch to src/signup.ts.",
          executed: true,
        };
        return new Response(JSON.stringify(approved), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Approve$/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Dry-Run Safety ON/i }));
    expect(screen.getByRole("button", { name: /Live Patch Mode/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Live Patch")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: /Confirm Approve/i }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    const approveCall = fetchMock.mock.calls.find(([url]) =>
      url.toString().includes("/svc/api/approve/c1-rename-42")
    );
    expect(JSON.parse(String(approveCall?.[1]?.body))).toEqual({ dry_run: false });
    expect(screen.getAllByText("approved_applied").length).toBeGreaterThanOrEqual(1);
  });

  it("supports approving stale flag cleanup and shows inline error if approve endpoint fails", async () => {
    let shouldFail = true;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.endsWith("/svc/api/health")) {
        return new Response(JSON.stringify(HEALTH_OK), { status: 200 });
      }
      if (url.endsWith("/svc/api/check")) {
        return new Response(JSON.stringify(PRELAUNCH_FIXTURE), { status: 200 });
      }
      if (url.endsWith("/svc/api/stale")) {
        return new Response(JSON.stringify(STALE_FIXTURE), { status: 200 });
      }
      if (url.endsWith("/svc/api/approve/stale-archive-legacy")) {
        if (shouldFail) {
          shouldFail = false;
          return new Response(JSON.stringify({ detail: "Flagsmith token missing" }), {
            status: 500,
          });
        }
        return new Response(
          JSON.stringify({
            ...STALE_FIXTURE.approvals[0],
            status: "approved_dry_run",
            dry_run: true,
            decided_at: "2026-11-27T17:18:00Z",
            audit_message: "Dry-run archive previewed for legacy_promo_banner.",
            executed: false,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<Home />);
    await waitFor(() => {
      expect(screen.getByText(/Pre-launch Check: signup-button-test/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Stale Flags$/i }));
    await waitFor(() => {
      expect(screen.getByText("legacy_promo_banner")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /Confirm Approve/i }));

    await waitFor(() => {
      expect(within(dialog).getByText(/Flagsmith token missing/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: /Confirm Approve/i }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(
      screen.getByText(/Dry-run archive previewed for legacy_promo_banner\./i)
    ).toBeInTheDocument();
  });
});
