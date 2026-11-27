"""TDD (RED): Unit tests for Flagsmith Pre-Launch Experiment Checks (C1-C8)."""

from __future__ import annotations

from checks.models import (
    ExperimentConfig,
    MetricConfig,
    MultivariateOption,
    Severity,
)
from checks.prelaunch import run_prelaunch_checks
from scanner.code_scanner import (
    ExposureCall,
    IdentifyCall,
    PlainFlagRead,
    ScanReport,
    TrackedEventCall,
)


def _valid_experiment() -> ExperimentConfig:
    return ExperimentConfig(
        id=101,
        name="signup-button-test",
        feature_name="signup_cta_copy",
        hypothesis="Changing CTA copy to 'Start free trial' will increase signup_completed by +5% within 14 days.",
        status="draft",
        metrics=[
            MetricConfig(
                id=1,
                name="Signup Completed",
                event_name="signup_completed",
                aggregation="occurrence",
            )
        ],
        multivariate_options=[
            MultivariateOption(id=1, value="Get started", default_percentage_allocation=50, key="control"),
            MultivariateOption(id=2, value="Start free trial", default_percentage_allocation=50, key="trial_copy"),
        ],
    )


def _valid_scan() -> ScanReport:
    return ScanReport(
        files_scanned=2,
        events_enabled=True,
        identify_calls=[IdentifyCall(identifier_expr="user.id", file="src/auth.ts", line=10)],
        exposure_calls=[
            ExposureCall(
                feature_name="signup_cta_copy",
                file="src/Button.tsx",
                line=15,
                method="useExperiment",
            )
        ],
        tracked_events=[
            TrackedEventCall(
                name="signup_completed",
                file="src/signup.ts",
                line=42,
                identifier_expr=None,
                has_value=False,
                method="trackEvent",
            )
        ],
    )


def test_clean_experiment_and_code_passes_all_checks() -> None:
    report = run_prelaunch_checks(_valid_experiment(), _valid_scan())
    assert report.ready_to_launch is True
    assert report.blocker_count == 0
    assert report.warning_count == 0
    assert any(f.check_id == "C1" and f.severity == Severity.OK for f in report.findings)
    assert any(f.check_id == "C2" and f.severity == Severity.OK for f in report.findings)


def test_c1_event_name_typo_is_blocker_with_proposed_fix() -> None:
    scan = _valid_scan()
    scan.tracked_events = [
        TrackedEventCall(
            name="signup_complete",
            file="src/signup.ts",
            line=42,
            method="trackEvent",
        )
    ]

    report = run_prelaunch_checks(_valid_experiment(), scan)
    c1 = next(f for f in report.findings if f.check_id == "C1")
    assert report.ready_to_launch is False
    assert c1.severity == Severity.BLOCKER
    assert "signup_completed" in c1.message
    assert "signup_complete" in c1.message
    assert "src/signup.ts:42" in c1.evidence_refs
    assert c1.proposed_action is not None
    assert c1.proposed_action.action_type == "replace_event_name"


def test_c2_plain_flag_read_without_exposure_call_is_blocker() -> None:
    scan = _valid_scan()
    scan.exposure_calls = []
    scan.plain_flag_reads = [
        PlainFlagRead(
            feature_name="signup_cta_copy",
            file="src/Button.tsx",
            line=15,
            method="getValue",
        )
    ]

    report = run_prelaunch_checks(_valid_experiment(), scan)
    c2 = next(f for f in report.findings if f.check_id == "C2")
    assert report.ready_to_launch is False
    assert c2.severity == Severity.BLOCKER
    assert "src/Button.tsx:15" in c2.evidence_refs
    assert c2.proposed_action is not None
    assert c2.proposed_action.action_type == "add_exposure_call"


def test_c3_mismatched_identity_between_exposure_and_conversion_is_blocker() -> None:
    scan = _valid_scan()
    scan.exposure_calls = [
        ExposureCall(
            feature_name="signup_cta_copy",
            file="app.py",
            line=18,
            method="get_experiment_flag",
            identifier_expr="anon_cookie_id",
        )
    ]
    scan.tracked_events = [
        TrackedEventCall(
            name="signup_completed",
            file="app.py",
            line=44,
            identifier_expr="account.user_id",
            method="track_event",
        )
    ]

    report = run_prelaunch_checks(_valid_experiment(), scan)
    c3 = next(f for f in report.findings if f.check_id == "C3")
    assert report.ready_to_launch is False
    assert c3.severity == Severity.BLOCKER
    assert "anon_cookie_id" in c3.message
    assert "account.user_id" in c3.message


def test_c4_weak_hypothesis_is_warning_with_suggested_rewrite() -> None:
    exp = _valid_experiment()
    exp.hypothesis = "improve signups"

    report = run_prelaunch_checks(exp, _valid_scan())
    c4 = next(f for f in report.findings if f.check_id == "C4")
    assert c4.severity == Severity.WARNING
    assert c4.proposed_action is not None
    assert c4.proposed_action.action_type == "update_hypothesis"
    # Warnings alone do not make ready_to_launch False, though surfaced clearly
    assert report.warning_count >= 1


def test_c5_multivariate_option_missing_key_is_blocker() -> None:
    exp = _valid_experiment()
    exp.multivariate_options[1].key = None

    report = run_prelaunch_checks(exp, _valid_scan())
    c5 = next(f for f in report.findings if f.check_id == "C5")
    assert report.ready_to_launch is False
    assert c5.severity == Severity.BLOCKER


def test_c7_sum_or_mean_metric_without_numeric_value_is_blocker() -> None:
    exp = _valid_experiment()
    exp.metrics = [
        MetricConfig(
            id=2,
            name="Order Revenue",
            event_name="purchase_completed",
            aggregation="sum",
        )
    ]
    scan = _valid_scan()
    scan.tracked_events = [
        TrackedEventCall(
            name="purchase_completed",
            file="src/checkout.ts",
            line=88,
            has_value=False,
            method="trackEvent",
        )
    ]

    report = run_prelaunch_checks(exp, scan)
    c7 = next(f for f in report.findings if f.check_id == "C7")
    assert report.ready_to_launch is False
    assert c7.severity == Severity.BLOCKER
    assert "sum" in c7.message.lower()


def test_c8_disabled_events_in_sdk_init_is_blocker() -> None:
    scan = _valid_scan()
    scan.events_enabled = False

    report = run_prelaunch_checks(_valid_experiment(), scan)
    c8 = next(f for f in report.findings if f.check_id == "C8")
    assert report.ready_to_launch is False
    assert c8.severity == Severity.BLOCKER
    assert c8.proposed_action is not None
    assert c8.proposed_action.action_type == "enable_events"
