"""TDD (RED): Unit tests for Flagsmith Bayesian Results Reader (Tool 2, R1-R5)."""

from __future__ import annotations

import math
from statistics import NormalDist

import pytest

from agent.verifier import verify_explanation
from checks.models import Severity
from checks.results import (
    ResultsReport,
    ResultsVerdict,
    VariantInference,
    VariantStatsInput,
    compute_variant_inference,
    evaluate_experiment_results,
    evaluate_from_flagsmith_payload,
    srm_p_value,
)


def test_variant_stats_input_mean_and_variance() -> None:
    stats = VariantStatsInput(
        key="control",
        n=100,
        sum=20.0,
        sum_squares=20.0,
        expected_share=0.5,
    )
    assert stats.mean == pytest.approx(0.2)
    assert stats.variance == pytest.approx((20.0 - 400.0 / 100.0) / 99.0)

    empty = VariantStatsInput(key="empty", n=0, sum=0.0, sum_squares=0.0)
    assert empty.mean == 0.0
    assert empty.variance == 0.0

    single = VariantStatsInput(key="single", n=1, sum=5.0, sum_squares=25.0)
    assert single.mean == 5.0
    assert single.variance == 0.0


def test_compute_variant_inference_delta_method_matches_exact_normal() -> None:
    control = VariantStatsInput(key="control", n=1000, sum=100.0, sum_squares=100.0)
    treatment = VariantStatsInput(key="variant", n=1000, sum=135.0, sum_squares=135.0)

    inf = compute_variant_inference(control, treatment)
    assert isinstance(inf, VariantInference)

    expected_lift = (0.135 - 0.100) / 0.100
    c_var = control.variance
    t_var = treatment.variance
    expected_se = math.sqrt(
        (t_var / 1000) / (0.100**2) + ((0.135**2) * (c_var / 1000)) / (0.100**4)
    )
    z_95 = 1.959963984540054

    assert inf.lift == pytest.approx(expected_lift)
    assert inf.ci_low == pytest.approx(expected_lift - z_95 * expected_se)
    assert inf.ci_high == pytest.approx(expected_lift + z_95 * expected_se)
    assert inf.chance_to_win == pytest.approx(NormalDist().cdf(expected_lift / expected_se))
    assert inf.chance_to_win > 0.95


def test_compute_variant_inference_guards_invalid_and_zero_baselines() -> None:
    zero_ctrl = VariantStatsInput(key="control", n=100, sum=0.0, sum_squares=0.0)
    treatment = VariantStatsInput(key="variant", n=100, sum=10.0, sum_squares=10.0)
    assert compute_variant_inference(zero_ctrl, treatment) is None

    tiny_ctrl = VariantStatsInput(key="control", n=1, sum=1.0, sum_squares=1.0)
    assert compute_variant_inference(tiny_ctrl, treatment) is None

    zero_var_a = VariantStatsInput(key="control", n=60, sum=60.0, sum_squares=60.0)
    zero_var_b = VariantStatsInput(key="variant", n=60, sum=60.0, sum_squares=60.0)
    assert compute_variant_inference(zero_var_a, zero_var_b) is None


def test_srm_p_value_chi_squared_and_null_guards() -> None:
    assert srm_p_value([500, 500], [0.5, 0.5]) == pytest.approx(1.0)
    assert srm_p_value([500, 500], [50.0, 50.0]) == pytest.approx(1.0)

    noisy_p = srm_p_value([510, 490], [0.5, 0.5])
    assert noisy_p is not None and noisy_p > 0.05

    skewed_p = srm_p_value([650, 350], [0.5, 0.5])
    assert skewed_p is not None and skewed_p < 0.001

    # Multi-arm (df = 2): exact survival exp(-chi2 / 2)
    multi_balanced = srm_p_value([340, 330, 330], [0.34, 0.33, 0.33])
    assert multi_balanced is not None and multi_balanced > 0.9
    multi_srm = srm_p_value([600, 200, 200], [0.34, 0.33, 0.33])
    assert multi_srm is not None and multi_srm < 0.001

    # 4-arm (df = 3): exercises incomplete gamma series (z < a + 1) and Lentz CF (z >= a + 1)
    four_arm_ok = srm_p_value([255, 245, 250, 250], [0.25, 0.25, 0.25, 0.25])
    assert four_arm_ok is not None and four_arm_ok > 0.9
    four_arm_srm = srm_p_value([400, 200, 200, 200], [0.25, 0.25, 0.25, 0.25])
    assert four_arm_srm is not None and four_arm_srm < 0.001

    # Null SRM guards (PR #8798)
    assert srm_p_value([], []) is None
    assert srm_p_value([100], [1.0]) is None
    assert srm_p_value([100, 100], [0.5]) is None
    assert srm_p_value([0, 0], [0.5, 0.5]) is None
    assert srm_p_value([-5, 100], [0.5, 0.5]) is None
    assert srm_p_value([100, 100], [0.0, 1.0]) is None
    assert srm_p_value([100, 100], [0.5, -0.5]) is None


def test_r1_sample_floor_blocks_shipping() -> None:
    small_ctrl = VariantStatsInput(key="control", n=30, sum=5.0, sum_squares=5.0)
    small_trt = VariantStatsInput(key="variant", n=30, sum=15.0, sum_squares=15.0)
    report: ResultsReport = evaluate_experiment_results(
        experiment_name="cta-test",
        metric_name="signup_completed",
        control=small_ctrl,
        treatment=small_trt,
        days_running=10,
    )
    r1 = next(f for f in report.findings if f.check_id == "R1")
    assert r1.severity == Severity.WARNING
    assert report.safe_to_ship is False
    assert report.verdict == ResultsVerdict.DO_NOT_SHIP
    assert all(f.proposed_action is None for f in report.findings)

    # >= 50 identities per arm, but < 5 total conversions for occurrence metric
    low_conv_ctrl = VariantStatsInput(key="control", n=80, sum=1.0, sum_squares=1.0)
    low_conv_trt = VariantStatsInput(key="variant", n=80, sum=3.0, sum_squares=3.0)
    low_conv_report = evaluate_experiment_results(
        experiment_name="cta-test",
        metric_name="signup_completed",
        control=low_conv_ctrl,
        treatment=low_conv_trt,
        aggregation="occurrence",
        days_running=10,
    )
    r1_conv = next(f for f in low_conv_report.findings if f.check_id == "R1")
    assert r1_conv.severity == Severity.WARNING
    assert low_conv_report.safe_to_ship is False

    # Sum metric does not require >= 5 occurrences floor
    sum_ctrl = VariantStatsInput(key="control", n=80, sum=1.5, sum_squares=0.05)
    sum_trt = VariantStatsInput(key="variant", n=80, sum=2.5, sum_squares=0.10)
    sum_report = evaluate_experiment_results(
        experiment_name="revenue-test",
        metric_name="order_total",
        control=sum_ctrl,
        treatment=sum_trt,
        aggregation="sum",
        days_running=10,
    )
    r1_sum = next(f for f in sum_report.findings if f.check_id == "R1")
    assert r1_sum.severity == Severity.OK


def test_r2_and_r3_inconclusive_between_5_and_95_and_ci_crosses_zero() -> None:
    ctrl = VariantStatsInput(key="control", n=500, sum=50.0, sum_squares=50.0)
    trt = VariantStatsInput(key="variant", n=500, sum=58.0, sum_squares=58.0)

    report = evaluate_experiment_results(
        experiment_name="signup-button-test",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=10,
        treatment_label="Start free trial",
    )
    r2 = next(f for f in report.findings if f.check_id == "R2")
    r3 = next(f for f in report.findings if f.check_id == "R3")

    assert r2.severity == Severity.WARNING
    assert "don't ship yet" in r2.message.lower()
    assert r3.severity == Severity.WARNING
    assert report.safe_to_ship is False
    assert report.verdict == ResultsVerdict.DO_NOT_SHIP
    assert report.chance_to_win_pct is not None
    assert 5.0 < report.chance_to_win_pct < 95.0
    assert report.ci_low_pct is not None and report.ci_low_pct <= 0.0
    assert report.ci_high_pct is not None and report.ci_high_pct >= 0.0


def test_r2_passes_95_but_r3_blocks_when_ci_still_crosses_zero() -> None:
    # Tune counts so one-sided chance_to_win is between 95% and 97.5% (1.645 < z < 1.96)
    ctrl = VariantStatsInput(key="control", n=1000, sum=100.0, sum_squares=100.0)
    trt = VariantStatsInput(key="variant", n=1000, sum=128.0, sum_squares=128.0)
    inf = compute_variant_inference(ctrl, trt)
    assert inf is not None
    assert 0.95 <= inf.chance_to_win < 0.975
    assert inf.ci_low <= 0.0 <= inf.ci_high

    report = evaluate_experiment_results(
        experiment_name="borderline-test",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=14,
    )
    r2 = next(f for f in report.findings if f.check_id == "R2")
    r3 = next(f for f in report.findings if f.check_id == "R3")
    assert r2.severity == Severity.OK
    assert r3.severity == Severity.WARNING
    assert report.safe_to_ship is False
    assert report.verdict == ResultsVerdict.DO_NOT_SHIP


def test_clear_winner_ships_with_human_approval_only() -> None:
    ctrl = VariantStatsInput(key="control", n=1000, sum=100.0, sum_squares=100.0)
    trt = VariantStatsInput(key="trial_copy", n=1000, sum=155.0, sum_squares=155.0)

    report = evaluate_experiment_results(
        experiment_name="signup-button-test",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=14,
        treatment_label="Start free trial",
    )
    assert report.verdict == ResultsVerdict.SHIP
    assert report.safe_to_ship is True
    assert report.chance_to_win_pct is not None and report.chance_to_win_pct >= 95.0
    assert report.ci_low_pct is not None and report.ci_low_pct > 0.0
    assert not any(f.check_id == "R5" for f in report.findings)

    actions = [f.proposed_action for f in report.findings if f.proposed_action is not None]
    assert len(actions) == 1
    assert actions[0].action_type == "complete_rollout_winner"
    assert actions[0].requires_human_approval is True

    assert report.evidence["metrics"] == ["signup_completed"]
    assert report.evidence["files"] == []
    assert any(str(round(report.lift_pct, 1)) in n for n in report.evidence["numbers"])

    summary_text = (
        f"Lift is +{report.lift_pct:.1f}% (95% CI {report.ci_low_pct:.1f}% to "
        f"{report.ci_high_pct:.1f}%), chance to win {report.chance_to_win_pct:.1f}%."
    )
    assert verify_explanation(summary_text, report.evidence).passed is True


def test_underperforming_treatment_triggers_rollback_verdict() -> None:
    ctrl = VariantStatsInput(key="control", n=1000, sum=155.0, sum_squares=155.0)
    trt = VariantStatsInput(key="variant_bad", n=1000, sum=100.0, sum_squares=100.0)

    report = evaluate_experiment_results(
        experiment_name="bad-variant-test",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=10,
    )
    r2 = next(f for f in report.findings if f.check_id == "R2")
    assert report.verdict == ResultsVerdict.ROLLBACK
    assert report.safe_to_ship is False
    assert r2.severity == Severity.WARNING
    assert "rollback" in r2.message.lower()


def test_lower_is_better_flips_win_logic() -> None:
    # Latency in ms: lower is better, treatment cuts mean from 200 to 150
    ctrl = VariantStatsInput(key="control", n=400, sum=80000.0, sum_squares=16_400_000.0)
    trt = VariantStatsInput(key="fast_path", n=400, sum=60000.0, sum_squares=9_400_000.0)

    win_report = evaluate_experiment_results(
        experiment_name="checkout-latency",
        metric_name="api_latency_ms",
        control=ctrl,
        treatment=trt,
        aggregation="mean",
        lower_is_better=True,
        days_running=10,
    )
    assert win_report.verdict == ResultsVerdict.SHIP
    assert win_report.safe_to_ship is True
    assert win_report.lift_pct is not None and win_report.lift_pct < 0.0
    assert win_report.chance_to_win_pct is not None and win_report.chance_to_win_pct >= 95.0

    # Reversed: treatment increases latency from 150 to 200 -> ROLLBACK
    lose_report = evaluate_experiment_results(
        experiment_name="checkout-latency",
        metric_name="api_latency_ms",
        control=trt,
        treatment=ctrl,
        aggregation="mean",
        lower_is_better=True,
        days_running=10,
    )
    assert lose_report.verdict == ResultsVerdict.ROLLBACK
    assert lose_report.safe_to_ship is False
    assert lose_report.chance_to_win_pct is not None and lose_report.chance_to_win_pct <= 5.0


def test_r4_srm_blocker_overrides_even_winning_numbers() -> None:
    ctrl = VariantStatsInput(key="control", n=700, sum=70.0, sum_squares=70.0, expected_share=0.5)
    trt = VariantStatsInput(key="variant", n=300, sum=90.0, sum_squares=90.0, expected_share=0.5)

    report = evaluate_experiment_results(
        experiment_name="skewed-exp",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=10,
    )
    r4 = next(f for f in report.findings if f.check_id == "R4")
    assert r4.severity == Severity.BLOCKER
    assert report.verdict == ResultsVerdict.INVALID_SRM
    assert report.safe_to_ship is False
    assert report.srm_p_value is not None and report.srm_p_value < 0.001
    assert all(f.proposed_action is None for f in report.findings)


def test_r5_peeking_advisory_under_7_days() -> None:
    ctrl = VariantStatsInput(key="control", n=200, sum=20.0, sum_squares=20.0)
    trt = VariantStatsInput(key="variant", n=200, sum=22.0, sum_squares=22.0)

    report = evaluate_experiment_results(
        experiment_name="early-look",
        metric_name="signup_completed",
        control=ctrl,
        treatment=trt,
        days_running=3,
    )
    r5 = next(f for f in report.findings if f.check_id == "R5")
    assert r5.severity == Severity.INFO
    assert "3 days (< 7 days)" in r5.message
    assert "3.9% to 13.4%" in r5.message


def test_evaluate_from_flagsmith_payload_parses_real_serializer_shape() -> None:
    experiment_payload = {
        "id": 42,
        "name": "signup-button-test",
        "feature_name": "signup_cta_copy",
        "metrics": [
            {
                "id": 7,
                "name": "Signup Completed",
                "event_name": "signup_completed",
                "aggregation": "occurrence",
                "direction": "increase",
            }
        ],
        "multivariate_options": [
            {"value": "Get started", "key": "control", "default_percentage_allocation": 50},
            {"value": "Start free trial", "key": "trial_copy", "default_percentage_allocation": 50},
        ],
    }
    results_payload = {
        "results": {
            "payload": {
                "metrics": [
                    {
                        "name": "Signup Completed",
                        "aggregation": "occurrence",
                        "srm_p_value": None,
                        "variants": [
                            {
                                "key": "control",
                                "is_control": True,
                                "n": 500,
                                "sum": 50.0,
                                "sum_squares": 50.0,
                                "expected_share": 0.5,
                            },
                            {
                                "key": "trial_copy",
                                "is_control": False,
                                "n": 500,
                                "sum": 56.0,
                                "sum_squares": 56.0,
                                "expected_share": 0.5,
                            },
                        ],
                    }
                ]
            }
        }
    }

    report = evaluate_from_flagsmith_payload(
        experiment_payload,
        results_payload,
        days_running=4,
    )
    assert report.experiment_name == "signup-button-test"
    assert report.metric_name == "Signup Completed"
    assert report.control_n == 500
    assert report.treatment_n == 500
    assert report.verdict == ResultsVerdict.DO_NOT_SHIP
    assert report.safe_to_ship is False
    assert report.srm_p_value == pytest.approx(1.0)
    assert any(f.check_id == "R5" and f.severity == Severity.INFO for f in report.findings)


def test_evaluate_zero_baseline_and_invalid_flagsmith_payload() -> None:
    zero_ctrl = VariantStatsInput(key="control", n=100, sum=0.0, sum_squares=0.0)
    trt = VariantStatsInput(key="variant", n=100, sum=12.0, sum_squares=12.0)
    report = evaluate_experiment_results(
        experiment_name="zero-base",
        metric_name="signup_completed",
        control=zero_ctrl,
        treatment=trt,
        days_running=8,
    )
    assert report.verdict == ResultsVerdict.DO_NOT_SHIP
    assert report.safe_to_ship is False
    assert report.lift_pct is None
    assert report.chance_to_win_pct is None

    with pytest.raises(ValueError, match="metrics"):
        evaluate_from_flagsmith_payload({"name": "bad"}, {"results": {"payload": {"metrics": []}}})

    # Dict-keyed variants + direction="decrease" + explicit srm_p_value
    dict_report = evaluate_from_flagsmith_payload(
        {
            "name": "latency-exp",
            "metrics": [{"name": "Latency ms", "aggregation": "mean", "direction": "decrease"}],
            "multivariate_options": [
                {"key": "control", "default_percentage_allocation": 50},
                {"key": "fast", "default_percentage_allocation": 50},
            ],
        },
        {
            "results": {
                "payload": {
                    "metrics": [
                        {
                            "name": "Latency ms",
                            "srm_p_value": 0.85,
                            "variants": {
                                "control": {"n": 400, "sum": 80000.0, "sum_squares": 16_400_000.0},
                                "fast": {"n": 400, "sum": 60000.0, "sum_squares": 9_400_000.0},
                            },
                        }
                    ]
                }
            }
        },
    )
    assert dict_report.verdict == ResultsVerdict.SHIP
    assert dict_report.srm_p_value == pytest.approx(0.85)

    # Also handles scenes-style experiment_name + expected_shares + metric_id lookup
    scene_report = evaluate_from_flagsmith_payload(
        {
            "experiment_name": "signup-button-test-v2",
            "expected_shares": {"control": 0.5, "trial_copy": 0.5},
            "metrics": [{"id": 2, "name": "Ignored"}, {"id": 1, "name": "Signup Completed"}],
        },
        {
            "results": {
                "payload": {
                    "srm_p_value": None,
                    "metrics": [
                        {
                            "metric_id": 1,
                            "variants": {
                                "control": {"n": 620, "sum": 75, "sum_squares": 75},
                                "trial_copy": {"n": 617, "sum": 83, "sum_squares": 83},
                            },
                        }
                    ],
                }
            }
        },
        days_running=4,
    )
    assert scene_report.experiment_name == "signup-button-test-v2"
    assert scene_report.metric_name == "Signup Completed"
    assert scene_report.verdict == ResultsVerdict.DO_NOT_SHIP
