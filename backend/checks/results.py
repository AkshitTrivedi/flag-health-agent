"""Deterministic Flagsmith Bayesian Experiment Results Reader (Tool 2, R1-R5)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from enum import StrEnum
from statistics import NormalDist
from typing import Any

from pydantic import BaseModel, Field

from checks.models import Finding, ProposedAction, Severity

DOCS_EXP = "https://docs.flagsmith.com/experimentation"
DOCS_STATS = "https://docs.flagsmith.com/experimentation/statistics"
DOCS_TROUBLESHOOT = "https://docs.flagsmith.com/experimentation/troubleshooting"

_Z_95 = 1.959963984540054
_MIN_ARM_SAMPLES = 50
_MIN_OCCURRENCE_CONVERSIONS = 5
_WIN_THRESHOLD = 0.95
_LOSS_THRESHOLD = 0.05
_SRM_P_THRESHOLD = 0.001
_MIN_DAYS_RUNNING = 7

_GAMMA_MAX_ITER = 200
_GAMMA_EPS = 3e-15
_FPMIN = 1e-300


class ResultsVerdict(StrEnum):
    """Deterministic experiment decision state."""

    SHIP = "SHIP"
    DO_NOT_SHIP = "DO_NOT_SHIP"
    ROLLBACK = "ROLLBACK"
    INVALID_SRM = "INVALID_SRM"


class VariantStatsInput(BaseModel):
    """Aggregated sufficient statistics for a single experiment variation."""

    key: str
    n: int
    sum: float
    sum_squares: float
    expected_share: float = 0.5

    @property
    def mean(self) -> float:
        """Sample mean of the metric across exposed identities."""
        if self.n <= 0:
            return 0.0
        return self.sum / self.n

    @property
    def variance(self) -> float:
        """Unbiased sample variance computed from sum and sum of squares."""
        if self.n <= 1:
            return 0.0
        raw = (self.sum_squares - (self.sum**2) / self.n) / (self.n - 1)
        return max(0.0, raw)


class VariantInference(BaseModel):
    """Relative lift, 95% credible interval, and win probability vs control."""

    lift: float
    ci_low: float
    ci_high: float
    chance_to_win: float


class ResultsReport(BaseModel):
    """Structured post-launch results verdict computed strictly by Python rules."""

    experiment_name: str
    metric_name: str
    verdict: ResultsVerdict
    safe_to_ship: bool
    control_n: int
    treatment_n: int
    lift_pct: float | None
    ci_low_pct: float | None
    ci_high_pct: float | None
    chance_to_win_pct: float | None
    srm_p_value: float | None
    days_running: int
    findings: list[Finding]
    evidence: dict[str, Any] = Field(default_factory=dict)


def compute_variant_inference(
    control: VariantStatsInput, treatment: VariantStatsInput
) -> VariantInference | None:
    """Compute delta-method relative lift, 95% credible interval, and win probability."""
    if control.n < 2 or treatment.n < 2:
        return None

    c_mean = control.mean
    if c_mean <= 0.0:
        return None

    t_mean = treatment.mean
    c_var = control.variance
    t_var = treatment.variance

    se_squared = (t_var / treatment.n) / (c_mean**2) + (
        (t_mean**2) * (c_var / control.n)
    ) / (c_mean**4)
    if se_squared <= 0.0 or not math.isfinite(se_squared):
        return None

    se = math.sqrt(se_squared)
    lift = (t_mean - c_mean) / c_mean
    ci_low = lift - _Z_95 * se
    ci_high = lift + _Z_95 * se
    chance_to_win = NormalDist().cdf(lift / se)

    return VariantInference(
        lift=lift,
        ci_low=ci_low,
        ci_high=ci_high,
        chance_to_win=chance_to_win,
    )


def _chi_squared_survival(chi2: float, df: int) -> float:
    """Upper tail P(X >= chi2) for chi-squared distribution with `df` degrees of freedom."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if chi2 <= 0.0:
        return 1.0
    if df == 1:
        return math.erfc(math.sqrt(chi2 / 2.0))
    if df == 2:
        return math.exp(-chi2 / 2.0)

    a = df / 2.0
    z = chi2 / 2.0
    log_prefactor = -z + a * math.log(z) - math.lgamma(a)

    if z < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(_GAMMA_MAX_ITER):
            ap += 1.0
            term *= z / ap
            total += term
            if abs(term) <= abs(total) * _GAMMA_EPS:
                break
        p_lower = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p_lower))

    b = z + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b if abs(b) > _FPMIN else 1.0 / _FPMIN
    h = d
    for i in range(1, _GAMMA_MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) <= _GAMMA_EPS:
            break
    q_upper = h * math.exp(log_prefactor)
    return max(0.0, min(1.0, q_upper))


def srm_p_value(
    observed: Sequence[int], expected_shares: Sequence[float]
) -> float | None:
    """Compute Pearson chi-squared Sample Ratio Mismatch p-value with null guards."""
    if not observed or len(observed) != len(expected_shares) or len(observed) < 2:
        return None
    if any(count < 0 for count in observed):
        return None
    total_observed = sum(observed)
    if total_observed <= 0:
        return None
    if any(not math.isfinite(share) or share <= 0.0 for share in expected_shares):
        return None

    total_share = sum(expected_shares)
    if total_share <= 0.0:
        return None

    chi2 = 0.0
    for count, share in zip(observed, expected_shares):
        expected = total_observed * (share / total_share)
        if expected <= 0.0:
            return None
        chi2 += ((count - expected) ** 2) / expected

    return _chi_squared_survival(chi2, len(observed) - 1)


def _check_r1_sample_floor(
    control: VariantStatsInput,
    treatment: VariantStatsInput,
    aggregation: str,
) -> tuple[Finding, bool]:
    total_conversions = control.sum + treatment.sum
    is_occurrence = aggregation.lower() == "occurrence"
    small_arms = control.n < _MIN_ARM_SAMPLES or treatment.n < _MIN_ARM_SAMPLES
    low_conversions = is_occurrence and total_conversions < _MIN_OCCURRENCE_CONVERSIONS

    if small_arms or low_conversions:
        reasons: list[str] = []
        if small_arms:
            reasons.append(
                f"arm sizes are {control.n} and {treatment.n} (< {_MIN_ARM_SAMPLES} per variant)"
            )
        if low_conversions:
            reasons.append(
                f"total conversions are {total_conversions:g} (< {_MIN_OCCURRENCE_CONVERSIONS} for occurrence metric)"
            )
        return (
            Finding(
                check_id="R1",
                title="Sample floor not met",
                severity=Severity.WARNING,
                message=(
                    f"Experiment has insufficient sample size ({'; '.join(reasons)}). "
                    "Hold decision until sample floor is met."
                ),
                doc_url=DOCS_STATS,
            ),
            False,
        )

    return (
        Finding(
            check_id="R1",
            title="Sample floor met",
            severity=Severity.OK,
            message=(
                f"Sample floor met ({control.n} control, {treatment.n} treatment identities)."
            ),
            doc_url=DOCS_STATS,
        ),
        True,
    )


def _check_r2_win_probability(
    *,
    control: VariantStatsInput,
    treatment_label: str,
    chance_to_win: float | None,
) -> Finding:
    if chance_to_win is None:
        return Finding(
            check_id="R2",
            title="Inconclusive win probability",
            severity=Severity.WARNING,
            message=(
                "Unable to compute Bayesian win probability due to zero baseline mean or variance. "
                "Don't ship yet."
            ),
            doc_url=DOCS_STATS,
        )

    pct = chance_to_win * 100.0
    if chance_to_win >= _WIN_THRESHOLD:
        return Finding(
            check_id="R2",
            title="Win probability meets 95% threshold",
            severity=Severity.OK,
            message=(
                f"'{treatment_label}' has {pct:.1f}% chance to beat '{control.key}' "
                f"(>= 95% threshold)."
            ),
            doc_url=DOCS_STATS,
        )

    if chance_to_win <= _LOSS_THRESHOLD:
        return Finding(
            check_id="R2",
            title="Treatment underperforming control",
            severity=Severity.WARNING,
            message=(
                f"'{treatment_label}' has only {pct:.1f}% chance to win (<= 5%). "
                f"Control '{control.key}' outperforms '{treatment_label}'; recommend rollback."
            ),
            doc_url=DOCS_STATS,
        )

    return Finding(
        check_id="R2",
        title="Inconclusive win probability",
        severity=Severity.WARNING,
        message=(
            f"'{treatment_label}' chance to win is {pct:.1f}% (between 5% and 95% threshold). "
            "Don't ship yet."
        ),
        doc_url=DOCS_STATS,
    )


def _check_r3_credible_interval(
    inf: VariantInference | None,
) -> tuple[Finding, bool]:
    if inf is None:
        return (
            Finding(
                check_id="R3",
                title="Credible interval unavailable",
                severity=Severity.WARNING,
                message="95% credible interval cannot be estimated without positive baseline variance.",
                doc_url=DOCS_STATS,
            ),
            True,
        )

    ci_low_pct = inf.ci_low * 100.0
    ci_high_pct = inf.ci_high * 100.0
    lift_pct = inf.lift * 100.0
    crosses_zero = inf.ci_low <= 0.0 <= inf.ci_high

    if crosses_zero:
        return (
            Finding(
                check_id="R3",
                title="Credible interval crosses zero",
                severity=Severity.WARNING,
                message=(
                    f"Lift is {lift_pct:+.1f}%, but 95% credible interval "
                    f"[{ci_low_pct:.1f}%, {ci_high_pct:.1f}%] crosses 0%."
                ),
                doc_url=DOCS_STATS,
            ),
            True,
        )

    return (
        Finding(
            check_id="R3",
            title="Credible interval excludes zero",
            severity=Severity.OK,
            message=(
                f"95% credible interval [{ci_low_pct:.1f}%, {ci_high_pct:.1f}%] "
                "is cleanly separated from 0%."
            ),
            doc_url=DOCS_STATS,
        ),
        False,
    )


def _check_r4_srm(
    control: VariantStatsInput,
    treatment: VariantStatsInput,
    p_value: float | None,
) -> tuple[Finding, bool]:
    if p_value is not None and p_value < _SRM_P_THRESHOLD:
        return (
            Finding(
                check_id="R4",
                title="Sample Ratio Mismatch (SRM) detected",
                severity=Severity.BLOCKER,
                message=(
                    f"Observed split {control.n}:{treatment.n} diverges from expected "
                    f"{control.expected_share:g}:{treatment.expected_share:g} "
                    f"(p={p_value:.6f} < 0.001). Experiment results are invalid."
                ),
                doc_url=DOCS_TROUBLESHOOT,
            ),
            True,
        )

    p_text = f"p={p_value:.4f}" if p_value is not None else "p=unavailable"
    return (
        Finding(
            check_id="R4",
            title="Sample ratio matches expected split",
            severity=Severity.OK,
            message=f"No Sample Ratio Mismatch detected ({control.n}:{treatment.n}, {p_text}).",
            doc_url=DOCS_STATS,
        ),
        False,
    )


def _build_numbers_evidence(
    *,
    control_n: int,
    treatment_n: int,
    days_running: int,
    lift_pct: float | None,
    ci_low_pct: float | None,
    ci_high_pct: float | None,
    chance_to_win_pct: float | None,
    srm_p: float | None,
) -> list[str]:
    nums: list[str] = [
        str(control_n),
        str(treatment_n),
        str(days_running),
        "0",
        "5",
        "7",
        "50",
        "95",
        "3.9",
        "13.4",
        "0.001",
    ]
    for pct in (lift_pct, ci_low_pct, ci_high_pct, chance_to_win_pct):
        if pct is not None:
            nums.extend([f"{pct:.1f}", f"{pct:.2f}", str(pct)])
    if srm_p is not None:
        nums.extend([f"{srm_p:.4f}", f"{srm_p:.6f}"])
    return list(dict.fromkeys(nums))


def evaluate_experiment_results(
    experiment_name: str,
    metric_name: str,
    control: VariantStatsInput,
    treatment: VariantStatsInput,
    *,
    aggregation: str = "occurrence",
    lower_is_better: bool = False,
    srm_p: float | None = None,
    days_running: int = 7,
    treatment_label: str = "variant",
) -> ResultsReport:
    """Evaluate R1-R5 statistical guardrails and return a deterministic verdict."""
    r1_finding, r1_passed = _check_r1_sample_floor(control, treatment, aggregation)

    inf = compute_variant_inference(control, treatment)
    chance_to_win: float | None = None
    if inf is not None:
        chance_to_win = (1.0 - inf.chance_to_win) if lower_is_better else inf.chance_to_win

    r2_finding = _check_r2_win_probability(
        control=control,
        treatment_label=treatment_label,
        chance_to_win=chance_to_win,
    )
    r3_finding, r3_crosses_zero = _check_r3_credible_interval(inf)

    resolved_srm_p = (
        srm_p
        if srm_p is not None
        else srm_p_value(
            [control.n, treatment.n],
            [control.expected_share, treatment.expected_share],
        )
    )
    r4_finding, r4_failed = _check_r4_srm(control, treatment, resolved_srm_p)

    # Determine final verdict strictly by code rules (human approval required to ship/rollback).
    if r4_failed:
        verdict = ResultsVerdict.INVALID_SRM
        safe_to_ship = False
    elif (
        r1_passed
        and inf is not None
        and chance_to_win is not None
        and chance_to_win >= _WIN_THRESHOLD
        and not r3_crosses_zero
    ):
        verdict = ResultsVerdict.SHIP
        safe_to_ship = True
        r2_finding = r2_finding.model_copy(
            update={
                "proposed_action": ProposedAction(
                    action_id=f"ship-{experiment_name}",
                    action_type="complete_rollout_winner",
                    label=f"Roll out '{treatment_label}' to 100%",
                    description=(
                        f"Conclude experiment '{experiment_name}' and roll out '{treatment.key}' "
                        "to 100% of users (requires human approval)."
                    ),
                    target=experiment_name,
                    payload={
                        "experiment_name": experiment_name,
                        "winner": treatment.key,
                        "treatment_label": treatment_label,
                    },
                    requires_human_approval=True,
                )
            }
        )
    elif r1_passed and chance_to_win is not None and chance_to_win <= _LOSS_THRESHOLD:
        verdict = ResultsVerdict.ROLLBACK
        safe_to_ship = False
        r2_finding = r2_finding.model_copy(
            update={
                "proposed_action": ProposedAction(
                    action_id=f"rollback-{experiment_name}",
                    action_type="rollback_experiment",
                    label=f"Roll back '{treatment_label}' to control",
                    description=(
                        f"End experiment '{experiment_name}' and revert traffic to '{control.key}' "
                        "(requires human approval)."
                    ),
                    target=experiment_name,
                    payload={
                        "experiment_name": experiment_name,
                        "control": control.key,
                        "losing_variant": treatment.key,
                    },
                    requires_human_approval=True,
                )
            }
        )
    else:
        verdict = ResultsVerdict.DO_NOT_SHIP
        safe_to_ship = False

    findings: list[Finding] = [r1_finding, r2_finding, r3_finding, r4_finding]

    if days_running < _MIN_DAYS_RUNNING:
        if verdict == ResultsVerdict.SHIP:
            verdict = ResultsVerdict.DO_NOT_SHIP
            safe_to_ship = False
            r2_finding.proposed_action = None
        findings.append(
            Finding(
                check_id="R5",
                title="Early look (peeking advisory)",
                severity=Severity.INFO,
                message=(
                    f"Experiment running for {days_running} days (< 7 days). "
                    "Repeated peeking inflates false winners from 3.9% to 13.4%."
                ),
                doc_url=DOCS_STATS,
            )
        )

    lift_pct = round(inf.lift * 100.0, 2) if inf is not None else None
    ci_low_pct = round(inf.ci_low * 100.0, 2) if inf is not None else None
    ci_high_pct = round(inf.ci_high * 100.0, 2) if inf is not None else None
    chance_to_win_pct = round(chance_to_win * 100.0, 2) if chance_to_win is not None else None

    return ResultsReport(
        experiment_name=experiment_name,
        metric_name=metric_name,
        verdict=verdict,
        safe_to_ship=safe_to_ship,
        control_n=control.n,
        treatment_n=treatment.n,
        lift_pct=lift_pct,
        ci_low_pct=ci_low_pct,
        ci_high_pct=ci_high_pct,
        chance_to_win_pct=chance_to_win_pct,
        srm_p_value=resolved_srm_p,
        days_running=days_running,
        findings=findings,
        evidence={
            "numbers": _build_numbers_evidence(
                control_n=control.n,
                treatment_n=treatment.n,
                days_running=days_running,
                lift_pct=lift_pct,
                ci_low_pct=ci_low_pct,
                ci_high_pct=ci_high_pct,
                chance_to_win_pct=chance_to_win_pct,
                srm_p=resolved_srm_p,
            ),
            "metrics": [metric_name],
            "files": [],
        },
    )


def _extract_variants_list(
    raw_variants: Any,
    alloc_shares: dict[str, float],
    aggregation: str,
) -> list[tuple[VariantStatsInput, bool, str]]:
    entries: list[dict[str, Any]] = []
    if isinstance(raw_variants, dict):
        for k, val in raw_variants.items():
            entry = dict(val) if isinstance(val, dict) else {}
            entry.setdefault("key", k)
            entries.append(entry)
    elif isinstance(raw_variants, list):
        entries = [dict(v) for v in raw_variants if isinstance(v, dict)]

    parsed: list[tuple[VariantStatsInput, bool, str]] = []
    for item in entries:
        key = str(
            item.get("key")
            or item.get("variation_key")
            or item.get("variant_key")
            or item.get("name")
            or item.get("value")
            or f"variant_{len(parsed)}"
        )
        n = int(
            item.get("n")
            if item.get("n") is not None
            else item.get("exposures") or item.get("count") or item.get("sample_size") or 0
        )
        total = float(
            item.get("sum")
            if item.get("sum") is not None
            else item.get("conversions") or item.get("total") or 0.0
        )
        if item.get("sum_squares") is not None:
            ss = float(item["sum_squares"])
        elif item.get("sum_of_squares") is not None:
            ss = float(item["sum_of_squares"])
        elif aggregation.lower() == "occurrence":
            ss = total
        else:
            ss = 0.0

        share_raw = item.get("expected_share")
        if share_raw is not None:
            share = float(share_raw)
        elif key in alloc_shares:
            share = alloc_shares[key]
        else:
            share = 0.5

        is_control = bool(
            item.get("is_control")
            or item.get("control")
            or key.lower() == "control"
        )
        label = str(item.get("label") or item.get("value") or key)
        parsed.append(
            (
                VariantStatsInput(
                    key=key,
                    n=n,
                    sum=total,
                    sum_squares=ss,
                    expected_share=share,
                ),
                is_control,
                label,
            )
        )
    return parsed


def evaluate_from_flagsmith_payload(
    experiment_payload: dict[str, Any],
    results_payload: dict[str, Any],
    *,
    days_running: int = 7,
) -> ResultsReport:
    """Parse Flagsmith ExperimentListSerializer + ExperimentResultsSerializer and evaluate R1-R5."""
    experiment_name = str(
        experiment_payload.get("name")
        or experiment_payload.get("experiment_name")
        or experiment_payload.get("feature_name")
        or "experiment"
    )
    exp_metrics = experiment_payload.get("metrics") or []

    inner = results_payload.get("results", results_payload)
    payload = inner.get("payload", inner) if isinstance(inner, dict) else {}
    metrics = payload.get("metrics") if isinstance(payload, dict) else None
    if not metrics or not isinstance(metrics, list):
        raise ValueError(
            "Experiment results payload must contain results.payload.metrics[0]."
        )

    metric_data = metrics[0]
    metric_id = metric_data.get("metric_id")
    matched_exp_metric = next(
        (m for m in exp_metrics if isinstance(m, dict) and metric_id is not None and m.get("id") == metric_id),
        exp_metrics[0] if exp_metrics else {},
    )
    metric_name = str(
        metric_data.get("name")
        or metric_data.get("metric_name")
        or matched_exp_metric.get("name")
        or matched_exp_metric.get("event_name")
        or "primary_metric"
    )
    aggregation = str(
        metric_data.get("aggregation")
        or matched_exp_metric.get("aggregation")
        or "occurrence"
    )

    if isinstance(metric_data.get("lower_is_better"), bool):
        lower_is_better = metric_data["lower_is_better"]
    elif isinstance(matched_exp_metric.get("lower_is_better"), bool):
        lower_is_better = matched_exp_metric["lower_is_better"]
    else:
        direction = str(
            metric_data.get("direction") or matched_exp_metric.get("direction") or "increase"
        ).lower()
        lower_is_better = direction in {"decrease", "down", "lower", "reduce"}

    alloc_shares: dict[str, float] = {}
    raw_expected_shares = experiment_payload.get("expected_shares")
    if isinstance(raw_expected_shares, dict):
        for k, val in raw_expected_shares.items():
            alloc_shares[str(k)] = float(val)

    mv_options = experiment_payload.get("multivariate_options") or []
    total_alloc = sum(
        float(opt.get("default_percentage_allocation") or 0.0)
        for opt in mv_options
        if isinstance(opt, dict)
    )
    if total_alloc > 0.0:
        for opt in mv_options:
            if not isinstance(opt, dict):
                continue
            share = float(opt.get("default_percentage_allocation") or 0.0) / total_alloc
            for alias in (opt.get("key"), opt.get("value")):
                if alias:
                    alloc_shares.setdefault(str(alias), share)

    parsed_variants = _extract_variants_list(
        metric_data.get("variants"), alloc_shares, aggregation
    )
    if len(parsed_variants) < 2:
        raise ValueError(
            "Experiment metric payload must include at least control and treatment variants."
        )

    ctrl_idx = next((i for i, (_, is_ctrl, _) in enumerate(parsed_variants) if is_ctrl), 0)
    trt_idx = next(i for i in range(len(parsed_variants)) if i != ctrl_idx)

    control_stats = parsed_variants[ctrl_idx][0]
    treatment_stats, _, treatment_label = parsed_variants[trt_idx]

    srm_p = metric_data.get("srm_p_value")
    if srm_p is None and isinstance(payload, dict):
        srm_p = payload.get("srm_p_value")
    if srm_p is None:
        srm_p = results_payload.get("srm_p_value")

    return evaluate_experiment_results(
        experiment_name=experiment_name,
        metric_name=metric_name,
        control=control_stats,
        treatment=treatment_stats,
        aggregation=aggregation,
        lower_is_better=lower_is_better,
        srm_p=float(srm_p) if srm_p is not None else None,
        days_running=days_running,
        treatment_label=treatment_label,
    )
