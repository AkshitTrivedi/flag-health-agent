"""TDD tests verifying the demo_app fixtures and 5 judge replay scenes."""

from __future__ import annotations

import json
import math
from pathlib import Path

from checks.models import ExperimentConfig, Severity
from checks.prelaunch import run_prelaunch_checks
from scanner.code_scanner import scan_codebase

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_APP_DIR = REPO_ROOT / "demo_app"
SCENES_FILE = DEMO_APP_DIR / "fixtures" / "scenes.json"


def _load_scenes() -> dict:
    assert SCENES_FILE.exists(), f"Missing scenes fixture at {SCENES_FILE}"
    return json.loads(SCENES_FILE.read_text(encoding="utf-8"))


def _findings_by_id(report) -> dict[str, list]:
    grouped: dict[str, list] = {}
    for finding in report.findings:
        grouped.setdefault(finding.check_id, []).append(finding)
    return grouped


def test_scenes_json_contains_all_required_scene_ids_and_metadata() -> None:
    data = _load_scenes()

    expected_ids = [
        "broken-signup",
        "identity-drift",
        "clean-ready",
        "results-inconclusive",
        "results-srm",
        "stale-flags",
    ]
    for scene_id in expected_ids:
        assert scene_id in data, f"Missing scene key '{scene_id}' in scenes.json"

    assert isinstance(data.get("scenes"), list)
    meta_ids = [entry["id"] for entry in data["scenes"]]
    for scene_id in expected_ids:
        assert scene_id in meta_ids, f"Missing '{scene_id}' in scenes metadata list"

    for entry in data["scenes"]:
        assert entry["id"]
        assert entry["title"]
        assert entry["tool"] in {"prelaunch_checker", "results_reader", "stale_flag_finder"}
        assert entry["description"]


def _scan_and_check_scene(scene_id: str):
    """Load a pre-launch scene, verify config parity with scenes.json, scan, and run C1-C8."""
    data = _load_scenes()
    scene = data[scene_id]
    code_dir = REPO_ROOT / scene["code_path"]
    config_file = code_dir / "experiment_config.json"

    assert code_dir.is_dir()
    assert config_file.is_file()
    raw_config = json.loads(config_file.read_text(encoding="utf-8"))
    assert scene["experiment"] == raw_config

    exp = ExperimentConfig.model_validate(raw_config)
    scan = scan_codebase(code_dir)
    assert scan.parse_warnings == []

    report = run_prelaunch_checks(exp, scan)
    assert report.auto_started is False
    assert scene["expected_summary"] == {
        "ready_to_launch": report.ready_to_launch,
        "blocker_count": report.blocker_count,
        "warning_count": report.warning_count,
        "auto_started": report.auto_started,
    }
    return scan, report, _findings_by_id(report)


def test_scene1_broken_signup_triggers_expected_c1_c2_c4_c8_findings() -> None:
    scan, report, by_id = _scan_and_check_scene("broken-signup")

    assert scan.files_scanned >= 3
    assert scan.events_enabled is False
    assert report.ready_to_launch is False

    assert by_id["C1"][0].severity == Severity.BLOCKER
    assert "signup_completed" in by_id["C1"][0].message
    assert "signup_complete" in by_id["C1"][0].message
    assert any(ref.startswith("src/signupHandler.ts:") for ref in by_id["C1"][0].evidence_refs)
    assert by_id["C1"][0].proposed_action is not None
    assert by_id["C1"][0].proposed_action.action_type == "replace_event_name"

    assert by_id["C2"][0].severity == Severity.BLOCKER
    assert any(ref.startswith("src/SignupButton.tsx:") for ref in by_id["C2"][0].evidence_refs)
    assert by_id["C2"][0].proposed_action is not None
    assert by_id["C2"][0].proposed_action.action_type == "add_exposure_call"

    assert by_id["C3"][0].severity == Severity.OK

    assert by_id["C4"][0].severity == Severity.WARNING
    assert by_id["C4"][0].proposed_action is not None
    assert by_id["C4"][0].proposed_action.action_type == "update_hypothesis"

    assert by_id["C5"][0].severity == Severity.OK

    assert by_id["C8"][0].severity == Severity.BLOCKER
    assert by_id["C8"][0].proposed_action is not None
    assert by_id["C8"][0].proposed_action.action_type == "enable_events"


def test_scene2_identity_drift_triggers_c3_and_c5_blockers_plus_tool3_refs() -> None:
    scan, report, by_id = _scan_and_check_scene("identity-drift")

    assert scan.files_scanned >= 1
    assert scan.events_enabled is True
    assert report.ready_to_launch is False

    plain_by_feature = {p.feature_name: p for p in scan.plain_flag_reads}
    assert "legacy_promo_banner" in plain_by_feature
    assert plain_by_feature["legacy_promo_banner"].method == "get_feature_value"
    assert "enable_ai_search" in plain_by_feature
    assert plain_by_feature["enable_ai_search"].method == "is_feature_enabled"

    assert by_id["C1"][0].severity == Severity.OK
    assert by_id["C2"][0].severity == Severity.OK
    assert by_id["C3"][0].severity == Severity.BLOCKER
    assert "anon_session_id" in by_id["C3"][0].message
    assert "account.user_id" in by_id["C3"][0].message
    assert by_id["C4"][0].severity == Severity.OK
    assert by_id["C5"][0].severity == Severity.BLOCKER
    assert by_id["C8"][0].severity == Severity.OK


def test_scene3_clean_ready_passes_all_prelaunch_checks() -> None:
    scan, report, by_id = _scan_and_check_scene("clean-ready")

    assert scan.files_scanned >= 3
    assert scan.events_enabled is True
    assert report.ready_to_launch is True
    assert report.blocker_count == 0
    assert report.warning_count == 0
    for check_id in ("C1", "C2", "C3", "C4", "C5", "C8"):
        assert by_id[check_id][0].severity == Severity.OK


def test_scene4_results_inconclusive_and_srm_payload_shapes() -> None:
    data = _load_scenes()

    # Scene 4a: Inconclusive results
    inc = data["results-inconclusive"]
    assert inc["days_running"] == 4
    assert inc["expected_shares"] == {"control": 0.5, "trial_copy": 0.5}

    inc_res = inc["results"]
    assert isinstance(inc_res["as_of"], str) and inc_res["as_of"]
    assert inc_res["is_final"] is False
    inc_payload = inc_res["payload"]
    assert inc_payload["srm_p_value"] > 0.05

    inc_metric = inc_payload["metrics"][0]
    assert inc_metric["metric_id"] == 1
    assert set(inc_metric["variants"].keys()) == {"control", "trial_copy"}
    for variant in inc_metric["variants"].values():
        assert {"n", "sum", "sum_squares"} <= set(variant.keys())
        assert variant["n"] >= 50

    inc_inf = inc_metric["inference"]["trial_copy"]
    assert 0.10 <= inc_inf["lift"] <= 0.12
    assert inc_inf["ci_low"] < 0 < inc_inf["ci_high"]
    assert 0.05 < inc_inf["chance_to_win"] < 0.95

    # Scene 4b: SRM results (820 vs 380 -> chi-squared p < 0.001)
    srm = data["results-srm"]
    assert srm["days_running"] == 6
    assert srm["expected_shares"] == {"control": 0.5, "trial_copy": 0.5}

    srm_res = srm["results"]
    assert isinstance(srm_res["as_of"], str) and srm_res["as_of"]
    assert srm_res["is_final"] is False
    srm_payload = srm_res["payload"]
    assert srm_payload["srm_p_value"] < 0.001

    srm_metric = srm_payload["metrics"][0]
    assert srm_metric["metric_id"] == 1
    n_ctrl = srm_metric["variants"]["control"]["n"]
    n_var = srm_metric["variants"]["trial_copy"]["n"]
    assert (n_ctrl, n_var) == (820, 380)

    total = n_ctrl + n_var
    expected_ctrl = total * srm["expected_shares"]["control"]
    expected_var = total * srm["expected_shares"]["trial_copy"]
    chi_sq = ((n_ctrl - expected_ctrl) ** 2) / expected_ctrl + (
        (n_var - expected_var) ** 2
    ) / expected_var
    computed_p = math.erfc(math.sqrt(chi_sq / 2.0))
    assert computed_p < 0.001


def test_scene5_stale_flags_records_and_codebase_cross_references() -> None:
    data = _load_scenes()
    stale_scene = data["stale-flags"]
    features = {f["name"]: f for f in stale_scene["features"]}

    assert set(features.keys()) >= {
        "legacy_promo_banner",
        "unused_dark_beta",
        "signup_cta_copy",
        "enable_ai_search",
    }

    legacy = features["legacy_promo_banner"]
    assert legacy["enabled"] is True
    assert legacy["rollout_percentage"] == 100
    assert legacy["age_days"] == 45
    assert legacy["stage"] == "stale"

    unused = features["unused_dark_beta"]
    assert unused["enabled"] is True
    assert unused["rollout_percentage"] == 100
    assert unused["age_days"] == 60

    active_exp = features["signup_cta_copy"]
    assert active_exp["is_active_experiment"] is True

    ai_search = features["enable_ai_search"]
    assert ai_search["rollout_percentage"] == 25
    assert ai_search["age_days"] == 12
    assert ai_search["stage"] == "live"

    # Cross-check references across demo_app codebase
    full_scan = scan_codebase(DEMO_APP_DIR)
    referenced_features = {x.feature_name for x in full_scan.exposure_calls} | {
        p.feature_name for p in full_scan.plain_flag_reads
    }
    assert "legacy_promo_banner" in referenced_features
    assert "enable_ai_search" in referenced_features
    assert "signup_cta_copy" in referenced_features
    assert "unused_dark_beta" not in referenced_features
