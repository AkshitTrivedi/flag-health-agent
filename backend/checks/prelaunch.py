"""Deterministic pre-launch experiment checks (C1-C8) grounded in Flagsmith docs."""

from __future__ import annotations

import difflib
import re

from checks.models import (
    ExperimentConfig,
    Finding,
    PreLaunchReport,
    ProposedAction,
    Severity,
)
from scanner.code_scanner import ScanReport

DOCS_EXP = "https://docs.flagsmith.com/experimentation"
DOCS_TROUBLESHOOT = "https://docs.flagsmith.com/experimentation/troubleshooting"
DOCS_METRICS = "https://docs.flagsmith.com/experimentation/metrics"


def _check_c1_event_names(exp: ExperimentConfig, scan: ScanReport) -> list[Finding]:
    if not exp.metrics:
        return [
            Finding(
                check_id="C1",
                title="Experiment metric missing",
                severity=Severity.BLOCKER,
                message=f"Experiment '{exp.name}' has no conversion metric attached.",
                doc_url=DOCS_METRICS,
            )
        ]

    code_events = {e.name: e for e in scan.tracked_events}
    findings: list[Finding] = []
    for metric in exp.metrics:
        expected = metric.event_name
        if expected in code_events:
            ev = code_events[expected]
            findings.append(
                Finding(
                    check_id="C1",
                    title="Metric event name matches code",
                    severity=Severity.OK,
                    message=f"Metric event '{expected}' matches {ev.method} call at {ev.file}:{ev.line}.",
                    doc_url=DOCS_METRICS,
                    evidence_refs=[f"{ev.file}:{ev.line}"],
                )
            )
            continue

        closest = difflib.get_close_matches(expected, list(code_events.keys()), n=1, cutoff=0.5)
        if closest:
            actual_ev = code_events[closest[0]]
            ref = f"{actual_ev.file}:{actual_ev.line}"
            findings.append(
                Finding(
                    check_id="C1",
                    title="Event name mismatch",
                    severity=Severity.BLOCKER,
                    message=(
                        f"Metric expects '{expected}' but code sends '{actual_ev.name}' at {ref}. "
                        "Flagsmith event matching is case-sensitive and exact."
                    ),
                    doc_url=DOCS_METRICS,
                    evidence_refs=[ref],
                    proposed_action=ProposedAction(
                        action_id=f"c1-rename-{actual_ev.line}",
                        action_type="replace_event_name",
                        label=f"Rename '{actual_ev.name}' -> '{expected}'",
                        description=f"Update {actual_ev.method} string in {ref} to match Flagsmith metric '{expected}'.",
                        target=actual_ev.file,
                        payload={
                            "file": actual_ev.file,
                            "line": actual_ev.line,
                            "old_event": actual_ev.name,
                            "new_event": expected,
                        },
                    ),
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="C1",
                    title="Conversion event call not found",
                    severity=Severity.BLOCKER,
                    message=(
                        f"Metric expects event '{expected}', but no matching trackEvent / track_event "
                        "call was found in the scanned codebase."
                    ),
                    doc_url=DOCS_METRICS,
                )
            )
    return findings


def _check_c2_exposures(exp: ExperimentConfig, scan: ScanReport) -> Finding:
    matching_exposures = [
        x for x in scan.exposure_calls if x.feature_name == exp.feature_name
    ]
    if matching_exposures:
        first = matching_exposures[0]
        ref = f"{first.file}:{first.line}"
        return Finding(
            check_id="C2",
            title="Experiment exposure tracking active",
            severity=Severity.OK,
            message=f"Exposure recorded via {first.method}('{exp.feature_name}') at {ref}.",
            doc_url=DOCS_EXP,
            evidence_refs=[ref],
        )

    matching_plain = [
        p for p in scan.plain_flag_reads if p.feature_name == exp.feature_name
    ]
    if matching_plain:
        first = matching_plain[0]
        ref = f"{first.file}:{first.line}"
        return Finding(
            check_id="C2",
            title="Missing experiment exposure call",
            severity=Severity.BLOCKER,
            message=(
                f"Code reads '{exp.feature_name}' via plain {first.method}() at {ref}, "
                "which does NOT record $flag_exposure. Switch to useExperiment / getExperimentFlag / get_experiment_flag."
            ),
            doc_url=DOCS_EXP,
            evidence_refs=[ref],
            proposed_action=ProposedAction(
                action_id=f"c2-exposure-{first.line}",
                action_type="add_exposure_call",
                label="Switch to experiment exposure call",
                description=f"Replace plain {first.method}('{exp.feature_name}') at {ref} with an exposure-recording call.",
                target=first.file,
                payload={
                    "file": first.file,
                    "line": first.line,
                    "feature_name": exp.feature_name,
                    "old_method": first.method,
                },
            ),
        )

    return Finding(
        check_id="C2",
        title="No exposure or flag evaluation found",
        severity=Severity.BLOCKER,
        message=(
            f"No exposure call (useExperiment / getExperimentFlag / get_experiment_flag) "
            f"found for feature '{exp.feature_name}'."
        ),
        doc_url=DOCS_EXP,
    )


def _check_c3_identity_consistency(exp: ExperimentConfig, scan: ScanReport) -> Finding:
    exposure_ids = {
        x.identifier_expr for x in scan.exposure_calls if x.feature_name == exp.feature_name and x.identifier_expr
    }
    plain_ids = {
        p.identifier_expr for p in scan.plain_flag_reads if p.feature_name == exp.feature_name and p.identifier_expr
    }
    global_ids = {i.identifier_expr for i in scan.identify_calls}
    conv_ids = {e.identifier_expr for e in scan.tracked_events if e.identifier_expr}

    seen_exposure_ids = exposure_ids or plain_ids or global_ids
    if not seen_exposure_ids:
        return Finding(
            check_id="C3",
            title="User identity missing before evaluation",
            severity=Severity.BLOCKER,
            message=(
                "No identify() or identifier argument found. Flagsmith skips $flag_exposure "
                "and cannot join conversions without a consistent user identifier."
            ),
            doc_url=DOCS_TROUBLESHOOT,
        )

    if conv_ids and seen_exposure_ids and not (conv_ids & seen_exposure_ids):
        exp_sample = min(seen_exposure_ids)
        conv_sample = min(conv_ids)
        refs = [f"{e.file}:{e.line}" for e in scan.tracked_events if e.identifier_expr == conv_sample]
        return Finding(
            check_id="C3",
            title="Identity mismatch between exposure and conversion",
            severity=Severity.BLOCKER,
            message=(
                f"Exposure uses identifier '{exp_sample}' while conversion trackEvent uses '{conv_sample}'. "
                "Exposures and conversions must share the exact same identifier to join."
            ),
            doc_url=DOCS_TROUBLESHOOT,
            evidence_refs=refs,
        )

    return Finding(
        check_id="C3",
        title="Consistent user identity",
        severity=Severity.OK,
        message=f"Exposure and conversion events align on identity context ({min(seen_exposure_ids)}).",
        doc_url=DOCS_TROUBLESHOOT,
    )


def _check_c4_hypothesis(exp: ExperimentConfig) -> Finding:
    hyp = exp.hypothesis.strip()
    has_magnitude = bool(re.search(r"\d+\s*%|\bby\s+\d+", hyp.lower()))
    has_timeframe = bool(re.search(r"\b\d+\s*(?:day|days|week|weeks|hour|hours)\b", hyp.lower()))
    metric_tokens = [m.event_name.lower() for m in exp.metrics] + [m.name.lower() for m in exp.metrics]
    has_metric = any(tok in hyp.lower() for tok in metric_tokens) if metric_tokens else False

    if len(hyp) >= 25 and has_magnitude and has_timeframe and has_metric:
        return Finding(
            check_id="C4",
            title="Hypothesis is complete and measurable",
            severity=Severity.OK,
            message="Hypothesis specifies the change, metric, target magnitude, and timeframe.",
            doc_url=DOCS_EXP,
        )

    metric_label = exp.metrics[0].event_name if exp.metrics else "primary_metric"
    suggested = (
        f"Updating '{exp.feature_name}' variant copy will increase '{metric_label}' "
        "by +5% within 14 days."
    )
    missing: list[str] = []
    if not has_metric:
        missing.append("target metric")
    if not has_magnitude:
        missing.append("expected magnitude")
    if not has_timeframe:
        missing.append("timeframe")

    return Finding(
        check_id="C4",
        title="Hypothesis lacks measurable criteria",
        severity=Severity.WARNING,
        message=(
            f"Hypothesis '{hyp or '<empty>'}' is missing {', '.join(missing) or 'clarity'}. "
            f"Suggested rewrite: \"{suggested}\""
        ),
        doc_url=DOCS_EXP,
        proposed_action=ProposedAction(
            action_id="c4-update-hypothesis",
            action_type="update_hypothesis",
            label="Apply structured hypothesis",
            description=f"Update experiment '{exp.name}' hypothesis in Flagsmith.",
            target=exp.name,
            payload={"experiment_name": exp.name, "hypothesis": suggested},
        ),
    )


def _check_c5_multivariate_keys(exp: ExperimentConfig) -> Finding:
    if len(exp.multivariate_options) < 2:
        return Finding(
            check_id="C5",
            title="Multivariate options incomplete",
            severity=Severity.BLOCKER,
            message=f"Feature '{exp.feature_name}' needs at least 2 multivariate options (control + variant).",
            doc_url=DOCS_EXP,
        )

    missing_keys = [opt.value for opt in exp.multivariate_options if not (opt.key and opt.key.strip())]
    if missing_keys:
        return Finding(
            check_id="C5",
            title="Multivariate variation missing key",
            severity=Severity.BLOCKER,
            message=(
                f"Variations {missing_keys} are missing a key. Flagsmith docs warn that "
                "variations without keys will not record exposures."
            ),
            doc_url=DOCS_EXP,
        )

    return Finding(
        check_id="C5",
        title="All multivariate variations have keys",
        severity=Severity.OK,
        message=f"Verified keys for {len(exp.multivariate_options)} multivariate variations.",
        doc_url=DOCS_EXP,
    )


def _check_c7_numeric_metric_values(exp: ExperimentConfig, scan: ScanReport) -> Finding | None:
    numeric_metrics = [
        m for m in exp.metrics if m.aggregation.lower() in {"sum", "mean"}
    ]
    if not numeric_metrics:
        return None

    code_events = {e.name: e for e in scan.tracked_events}
    for metric in numeric_metrics:
        ev = code_events.get(metric.event_name)
        if ev and not ev.has_value:
            ref = f"{ev.file}:{ev.line}"
            return Finding(
                check_id="C7",
                title="Numeric metric missing event value",
                severity=Severity.BLOCKER,
                message=(
                    f"Metric '{metric.name}' uses '{metric.aggregation}' aggregation, "
                    f"but {ev.method}('{ev.name}') at {ref} does not pass a numeric value."
                ),
                doc_url=DOCS_METRICS,
                evidence_refs=[ref],
            )
    return Finding(
        check_id="C7",
        title="Numeric metric value present",
        severity=Severity.OK,
        message="Sum/Mean metric calls pass numeric values.",
        doc_url=DOCS_METRICS,
    )


def _check_c8_events_enabled(scan: ScanReport) -> Finding:
    if scan.events_enabled is True:
        return Finding(
            check_id="C8",
            title="Flagsmith SDK event pipeline enabled",
            severity=Severity.OK,
            message="SDK client initialized with events enabled.",
            doc_url=DOCS_TROUBLESHOOT,
        )
    return Finding(
        check_id="C8",
        title="Flagsmith SDK events disabled or omitted",
        severity=Severity.BLOCKER,
        message=(
            "Flagsmith SDK is initialized without events enabled (enableEvents: true / enable_events=True). "
            "Exposures and trackEvent calls are silently ignored when events are off."
        ),
        doc_url=DOCS_TROUBLESHOOT,
        proposed_action=ProposedAction(
            action_id="c8-enable-events",
            action_type="enable_events",
            label="Enable Flagsmith events in SDK init",
            description="Set enableEvents: true (JS/TS) or enable_events=True (Python).",
            target="sdk_init",
            payload={"enable_events": True},
        ),
    )


def run_prelaunch_checks(
    experiment: ExperimentConfig, scan: ScanReport
) -> PreLaunchReport:
    """Run all deterministic C1-C8 pre-launch checks and aggregate the verdict."""
    findings: list[Finding] = []
    findings.extend(_check_c1_event_names(experiment, scan))
    findings.append(_check_c2_exposures(experiment, scan))
    findings.append(_check_c3_identity_consistency(experiment, scan))
    findings.append(_check_c4_hypothesis(experiment))
    findings.append(_check_c5_multivariate_keys(experiment))
    c7 = _check_c7_numeric_metric_values(experiment, scan)
    if c7 is not None:
        findings.append(c7)
    findings.append(_check_c8_events_enabled(scan))

    blockers = sum(1 for f in findings if f.severity == Severity.BLOCKER)
    warnings = sum(1 for f in findings if f.severity == Severity.WARNING)
    oks = sum(1 for f in findings if f.severity == Severity.OK)

    all_refs = sorted({ref for f in findings for ref in f.evidence_refs})
    all_events = sorted(
        {m.event_name for m in experiment.metrics} | {e.name for e in scan.tracked_events}
    )

    return PreLaunchReport(
        experiment_name=experiment.name,
        feature_name=experiment.feature_name,
        ready_to_launch=(blockers == 0),
        blocker_count=blockers,
        warning_count=warnings,
        ok_count=oks,
        findings=findings,
        auto_started=False,
        evidence={
            "files": all_refs,
            "events": all_events,
            "numbers": [str(blockers), str(warnings), str(oks)],
        },
    )
