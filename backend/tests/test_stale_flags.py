"""TDD (RED): Unit tests for Flagsmith Stale Flag Finder (Tool 3)."""

from __future__ import annotations

from pathlib import Path

from agent.verifier import verify_explanation
from checks.models import Severity
from checks.stale import (
    FlagRecord,
    StaleFlagsReport,
    analyze_stale_flags,
    find_flag_references,
)


def test_find_flag_references_ignores_comments_and_partial_matches() -> None:
    sources = {
        "backend/routes.py": (
            '"""Module mentioning old_banner in docstring."""\n'
            "# client.is_feature_enabled('old_banner')\n"
            "def show_ui(flags):\n"
            '    other = flags.is_feature_enabled("old_banner_v2")\n'
            '    return flags.is_feature_enabled("old_banner")\n'
        ),
        "frontend/Banner.tsx": (
            '// flagsmith.hasFeature("old_banner")\n'
            '/* flagsmith.getValue("old_banner") */\n'
            'const v2 = flagsmith.hasFeature("old_banner_v2");\n'
            'const on = flagsmith.hasFeature("old_banner");\n'
            'const exp = useExperiment("active_exp");\n'
        ),
    }

    refs = find_flag_references(sources, ["old_banner", "active_exp", "dead_flag"])

    assert refs["old_banner"] == [
        "backend/routes.py:5",
        "frontend/Banner.tsx:4",
    ]
    assert refs["active_exp"] == ["frontend/Banner.tsx:5"]
    assert refs["dead_flag"] == []


def test_find_flag_references_skips_ignored_directories_on_disk(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "App.tsx").write_text(
        'export const x = flagsmith.hasFeature("checkout_v2");\n',
        encoding="utf-8",
    )

    for ignored_dir in [".git", ".venv", "node_modules", ".next"]:
        d = tmp_path / ignored_dir
        d.mkdir()
        (d / "noise.ts").write_text(
            'flagsmith.hasFeature("checkout_v2");\nflagsmith.hasFeature("ghost_flag");\n',
            encoding="utf-8",
        )

    refs = find_flag_references(tmp_path, ["checkout_v2", "ghost_flag"])
    assert refs["checkout_v2"] == ["src/App.tsx:1"]
    assert refs["ghost_flag"] == []


def test_analyze_stale_flags_classifies_statuses_protects_experiments_and_skips_archived() -> None:
    sources = {
        "src/Checkout.tsx": (
            'const exp = useExperiment("pricing_ab_test");\n'
            'const old = flagsmith.hasFeature("legacy_banner");\n'
            'const rollout = flagsmith.hasFeature("gradual_search");\n'
            'const fresh = flagsmith.hasFeature("new_navbar");\n'
            'const tagged = flagsmith.hasFeature("stage_marked_flag");\n'
        ),
    }

    flags = [
        FlagRecord(
            name="already_archived",
            feature_id=1,
            is_archived=True,
            rollout_percentage=100.0,
            age_days=120,
        ),
        FlagRecord(
            name="pricing_ab_test",
            feature_id=2,
            enabled=True,
            rollout_percentage=100.0,
            age_days=90,
            is_active_experiment=True,
        ),
        FlagRecord(
            name="unused_kill_switch",
            feature_id=3,
            enabled=True,
            rollout_percentage=0.0,
            age_days=15,
        ),
        FlagRecord(
            name="legacy_banner",
            feature_id=4,
            enabled=True,
            rollout_percentage=100.0,
            age_days=45,
        ),
        FlagRecord(
            name="stage_marked_flag",
            feature_id=5,
            enabled=True,
            rollout_percentage=100.0,
            age_days=10,
            lifecycle_stage="TO_REMOVE",
        ),
        FlagRecord(
            name="gradual_search",
            feature_id=6,
            enabled=True,
            rollout_percentage=50.0,
            age_days=60,
        ),
        FlagRecord(
            name="new_navbar",
            feature_id=7,
            enabled=True,
            rollout_percentage=100.0,
            age_days=5,
        ),
    ]

    report: StaleFlagsReport = analyze_stale_flags(flags, sources, stale_age_days=30)

    assert report.total_flags == 6
    assert report.protected_count == 1
    assert report.dead_count == 1
    assert report.stale_count == 2
    assert report.healthy_count == 2

    by_name = {item.flag_name: item for item in report.items}
    assert "already_archived" not in by_name

    # Active experiment is protected from archival
    exp_item = by_name["pricing_ab_test"]
    assert exp_item.status == "ACTIVE_EXPERIMENT"
    assert exp_item.severity == Severity.OK
    assert exp_item.proposed_action is None

    # Dead unreferenced flag
    dead_item = by_name["unused_kill_switch"]
    assert dead_item.status == "DEAD_UNREFERENCED"
    assert dead_item.severity == Severity.WARNING
    assert dead_item.code_refs == []
    assert dead_item.proposed_action is not None
    assert dead_item.proposed_action.action_id == "archive-unused_kill_switch"
    assert dead_item.proposed_action.action_type == "archive_flag"
    assert dead_item.proposed_action.requires_human_approval is True
    assert dead_item.proposed_action.payload == {
        "flag_name": "unused_kill_switch",
        "feature_id": 3,
    }

    # Stale 100% rolled out >= 30d
    stale_item = by_name["legacy_banner"]
    assert stale_item.status == "STALE_100_PCT"
    assert stale_item.severity == Severity.WARNING
    assert stale_item.code_refs == ["src/Checkout.tsx:2"]
    assert stale_item.proposed_action is not None
    assert stale_item.proposed_action.action_type == "archive_flag"

    # Stale via lifecycle_stage="TO_REMOVE"
    staged_item = by_name["stage_marked_flag"]
    assert staged_item.status == "STALE_100_PCT"
    assert staged_item.severity == Severity.WARNING
    assert staged_item.proposed_action is not None

    # Healthy partial rollout + recent 100% rollout
    assert by_name["gradual_search"].status == "HEALTHY"
    assert by_name["gradual_search"].severity == Severity.OK
    assert by_name["gradual_search"].proposed_action is None
    assert by_name["new_navbar"].status == "HEALTHY"
    assert by_name["new_navbar"].severity == Severity.OK

    # Evidence is populated for verifier compatibility
    assert "src/Checkout.tsx:2" in report.evidence["files"]
    assert "legacy_banner" in report.evidence["flags"]
    assert "100" in report.evidence["numbers"]
    prose = (
        f"Found {report.stale_count} stale flags at 100% rollout including "
        "legacy_banner (src/Checkout.tsx:2)."
    )
    assert verify_explanation(prose, report.evidence).passed is True


def test_stale_flags_edge_cases_disabled_lowercase_stage_and_syntax_errors(tmp_path: Path) -> None:
    assert find_flag_references(tmp_path / "does-not-exist", ["flag_a"]) == {"flag_a": []}
    assert find_flag_references(tmp_path, []) == {}

    sources = {
        "broken.py": "def bad(:\n    pass\n",
        "module.mjs": 'const k = `stale_lower`;\n// const x = "disabled_flag";\n',
        "toggle.jsx": 'export const El = () => <Comp flag={"disabled_flag"} />;\n',
    }
    flags = [
        FlagRecord(
            name="disabled_flag",
            enabled=False,
            rollout_percentage=100.0,
            age_days=90,
        ),
        FlagRecord(
            name="stale_lower",
            enabled=True,
            rollout_percentage=100.0,
            age_days=5,
            lifecycle_stage="Stale",
        ),
    ]

    report = analyze_stale_flags(flags, sources, stale_age_days=30)
    by_name = {item.flag_name: item for item in report.items}
    assert by_name["disabled_flag"].status == "HEALTHY"
    assert by_name["disabled_flag"].code_refs == ["toggle.jsx:1"]
    assert by_name["stale_lower"].status == "STALE_100_PCT"
    assert by_name["stale_lower"].code_refs == ["module.mjs:1"]

    # Also supports Flagsmith/fixture payloads using `id` and `stage` aliases
    validated = FlagRecord.model_validate(
        {
            "id": 301,
            "name": "stale_lower",
            "enabled": True,
            "rollout_percentage": 100,
            "age_days": 45,
            "stage": "stale",
        }
    )
    assert validated.feature_id == 301
    assert validated.lifecycle_stage == "stale"
