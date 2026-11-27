"""TDD (RED): Unit tests for multi-language Flagsmith SDK Code Scanner (Python AST + JS/TS)."""

from __future__ import annotations

from pathlib import Path

from scanner.code_scanner import ScanReport, scan_codebase


def test_scanner_extracts_js_ts_experiment_calls_and_ignores_comments(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "flagsmith.ts").write_text(
        """
import flagsmith from "@flagsmith/flagsmith";

export async function initFlags(userId: string) {
  await flagsmith.init({
    environmentID: "env-123",
    enableEvents: true,
  });
  await flagsmith.identify(userId);
}
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "src" / "Button.tsx").write_text(
        """
import { useExperiment } from "@flagsmith/flagsmith/react";

export function TrialButton() {
  const flag = useExperiment("signup-button-test");
  return <button>{String(flag?.value ?? "Start")}</button>;
}
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "src" / "signup.ts").write_text(
        """
import flagsmith from "@flagsmith/flagsmith";

export function onSignup() {
  // flagsmith.trackEvent("ignored_comment_event");
  /* flagsmith.trackEvent("ignored_block_comment"); */
  flagsmith.trackEvent("signup_complete", { value: 1 });
}
""".strip(),
        encoding="utf-8",
    )

    report: ScanReport = scan_codebase(tmp_path)

    assert report.events_enabled is True
    assert [e.name for e in report.tracked_events] == ["signup_complete"]
    assert report.tracked_events[0].file.endswith("src/signup.ts")
    assert report.tracked_events[0].line == 6
    assert report.tracked_events[0].has_value is True

    assert [x.feature_name for x in report.exposure_calls] == ["signup-button-test"]
    assert report.exposure_calls[0].method == "useExperiment"
    assert report.exposure_calls[0].file.endswith("src/Button.tsx")
    assert len(report.identify_calls) == 1
    assert report.identify_calls[0].identifier_expr == "userId"


def test_scanner_extracts_python_sdk_calls_via_ast_and_detects_missing_exposure(
    tmp_path: Path,
) -> None:
    (tmp_path / "app.py").write_text(
        """
from flagsmith import Flagsmith

client = Flagsmith(environment_key="ser.abc", enable_events=False)

def show_button(user_id: str):
    # Only calls get_identity_flags + get_feature_value (NO get_experiment_flag!)
    flags = client.get_identity_flags(identifier=user_id)
    return flags.get_feature_value("signup-button-test")

def complete_signup(account_id: str):
    # client.track_event("commented_out")
    client.track_event("signup_completed", identifier=account_id)
""".strip(),
        encoding="utf-8",
    )

    report = scan_codebase(tmp_path)

    assert report.events_enabled is False
    assert report.exposure_calls == []
    assert len(report.plain_flag_reads) == 1
    assert report.plain_flag_reads[0].feature_name == "signup-button-test"
    assert report.plain_flag_reads[0].identifier_expr == "user_id"

    assert len(report.tracked_events) == 1
    ev = report.tracked_events[0]
    assert ev.name == "signup_completed"
    assert ev.identifier_expr == "account_id"
    assert ev.has_value is False
    assert ev.line == 12


def test_scanner_handles_empty_folder_and_syntax_errors_gracefully(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    empty_report = scan_codebase(empty_dir)
    assert empty_report.files_scanned == 0
    assert empty_report.tracked_events == []

    bad_dir = tmp_path / "broken_syntax"
    bad_dir.mkdir()
    (bad_dir / "broken.py").write_text("def oops(:\n    pass", encoding="utf-8")
    (bad_dir / "good.ts").write_text(
        'flagsmith.getExperimentFlag("hero-copy");\nflagsmith.trackEvent("clicked_cta");',
        encoding="utf-8",
    )
    mixed_report = scan_codebase(bad_dir)
    assert mixed_report.files_scanned == 2
    assert len(mixed_report.parse_warnings) == 1
    assert [x.feature_name for x in mixed_report.exposure_calls] == ["hero-copy"]
    assert [e.name for e in mixed_report.tracked_events] == ["clicked_cta"]
