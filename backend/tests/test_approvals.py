"""TDD (RED): Unit tests for human-in-the-loop ApprovalStore & safe remediation execution."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from agent.approvals import ApprovalRecord, ApprovalStore
from checks.models import ProposedAction
from flagsmith_client import FlagsmithClient


def _sample_actions() -> list[ProposedAction]:
    return [
        ProposedAction(
            action_id="act-rename",
            action_type="replace_event_name",
            label="Rename 'signup_complete' -> 'signup_completed'",
            description="Fix conversion event typo in src/signup.ts:2.",
            target="src/signup.ts",
            payload={
                "file": "src/signup.ts",
                "line": 2,
                "old_event": "signup_complete",
                "new_event": "signup_completed",
            },
        ),
        ProposedAction(
            action_id="act-exposure",
            action_type="add_exposure_call",
            label="Switch to experiment exposure call",
            description="Replace plain getValue with getExperimentFlag.",
            target="src/Button.tsx",
            payload={
                "file": "src/Button.tsx",
                "line": 1,
                "feature_name": "signup_cta_copy",
                "old_method": "getValue",
            },
        ),
        ProposedAction(
            action_id="act-events",
            action_type="enable_events",
            label="Enable Flagsmith events in SDK init",
            description="Set enableEvents: true.",
            target="src/flagsmith.ts",
            payload={"file": "src/flagsmith.ts", "enable_events": True},
        ),
        ProposedAction(
            action_id="act-hypothesis",
            action_type="update_hypothesis",
            label="Apply structured hypothesis",
            description="Update hypothesis in Flagsmith.",
            target="signup-button-test",
            payload={
                "environment_key": "env_1",
                "experiment_id": 101,
                "experiment_name": "signup-button-test",
                "hypothesis": "Updating 'signup_cta_copy' will increase 'signup_completed' by +5% within 14 days.",
            },
        ),
        ProposedAction(
            action_id="act-archive",
            action_type="archive_flag",
            label="Archive stale feature flag",
            description="Archive old_banner in Flagsmith.",
            target="old_banner",
            payload={
                "project_id": 42,
                "feature_id": 7,
                "feature_name": "old_banner",
            },
        ),
    ]


def test_register_actions_builds_pending_records_and_diff_previews() -> None:
    store = ApprovalStore()
    records = store.register_actions("scene-1", _sample_actions())

    assert len(records) == 5
    assert all(isinstance(r, ApprovalRecord) for r in records)
    assert all(r.status == "pending" for r in records)
    assert all(r.executed is False for r in records)
    assert all(r.decided_at is None for r in records)
    assert all(r.created_at for r in records)
    assert all("-" in r.diff_preview and "+" in r.diff_preview for r in records)

    rename_rec = store.get("act-rename")
    assert rename_rec is not None
    assert "signup_complete" in rename_rec.diff_preview
    assert "signup_completed" in rename_rec.diff_preview

    assert store.get("missing-id") is None
    assert len(store.list_records()) == 5


async def test_approve_unknown_id_raises_key_error() -> None:
    store = ApprovalStore()
    with pytest.raises(KeyError):
        await store.approve("does-not-exist")


@pytest.mark.parametrize(
    "forbidden_type",
    ["start_experiment", "launch_experiment", "auto_start", "experiment_launch"],
)
async def test_approve_forbidden_start_or_launch_raises_permission_error(
    forbidden_type: str,
) -> None:
    store = ApprovalStore()
    store.register_actions(
        "scene-safety",
        [
            ProposedAction(
                action_id="act-forbidden",
                action_type=forbidden_type,
                label="Start experiment",
                description="Must never auto-run.",
                target="signup-button-test",
            )
        ],
    )

    with pytest.raises(PermissionError):
        await store.approve("act-forbidden", dry_run=True)
    with pytest.raises(PermissionError):
        await store.approve("act-forbidden", dry_run=False)


async def test_approve_dry_run_logs_audit_without_mutating_disk_or_flagsmith(
    tmp_path: Path,
) -> None:
    src_file = tmp_path / "src" / "signup.ts"
    src_file.parent.mkdir(parents=True)
    original = 'export function complete() {\n  flagsmith.trackEvent("signup_complete");\n}\n'
    src_file.write_text(original, encoding="utf-8")

    store = ApprovalStore()
    store.register_actions("scene-1", _sample_actions())

    rec = await store.approve("act-rename", dry_run=True, workspace_root=tmp_path)
    assert rec.status == "approved_dry_run"
    assert rec.dry_run is True
    assert rec.executed is False
    assert rec.decided_at is not None
    assert "dry" in rec.audit_message.lower()
    assert src_file.read_text(encoding="utf-8") == original

    with respx.mock as router:
        patch_route = router.patch(
            "https://api.flagsmith.com/api/v1/environments/env_1/experiments/101/"
        ).mock(return_value=httpx.Response(200, json={"id": 101}))
        client = FlagsmithClient(api_token="pat_123")
        hyp_rec = await store.approve(
            "act-hypothesis", dry_run=True, flagsmith_client=client
        )
        await client.aclose()

    assert patch_route.called is False
    assert hyp_rec.status == "approved_dry_run"
    assert hyp_rec.executed is False


@pytest.mark.parametrize(
    "bad_path",
    [
        "../outside.ts",
        "src/../../outside.ts",
        "/etc/passwd",
    ],
)
async def test_approve_live_rejects_path_traversal_with_value_error(
    tmp_path: Path, bad_path: str
) -> None:
    outside = tmp_path.parent / "outside.ts"
    outside.write_text('flagsmith.trackEvent("signup_complete");\n', encoding="utf-8")

    store = ApprovalStore()
    store.register_actions(
        "scene-traversal",
        [
            ProposedAction(
                action_id="act-bad-path",
                action_type="replace_event_name",
                label="Bad path",
                description="Attempt traversal",
                target=bad_path,
                payload={
                    "file": bad_path,
                    "line": 1,
                    "old_event": "signup_complete",
                    "new_event": "signup_completed",
                },
            )
        ],
    )

    with pytest.raises(ValueError):
        await store.approve("act-bad-path", dry_run=False, workspace_root=tmp_path)


async def test_approve_live_applies_code_patches_safely(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)

    signup = src_dir / "signup.ts"
    signup.write_text(
        'export function complete() {\n  flagsmith.trackEvent("signup_complete");\n}\n',
        encoding="utf-8",
    )

    button = src_dir / "Button.tsx"
    button.write_text(
        'const label = flagsmith.getValue("signup_cta_copy");\n',
        encoding="utf-8",
    )

    sdk_init = src_dir / "flagsmith.ts"
    sdk_init.write_text(
        'flagsmith.init({\n  environmentID: "env_1",\n  enableEvents: false,\n});\n',
        encoding="utf-8",
    )

    store = ApprovalStore()
    store.register_actions("scene-1", _sample_actions())

    r1 = await store.approve("act-rename", dry_run=False, workspace_root=tmp_path)
    r2 = await store.approve("act-exposure", dry_run=False, workspace_root=tmp_path)
    r3 = await store.approve("act-events", dry_run=False, workspace_root=tmp_path)

    assert r1.status == "approved_applied"
    assert r1.executed is True
    assert r1.dry_run is False
    assert r1.decided_at is not None
    assert 'trackEvent("signup_completed")' in signup.read_text(encoding="utf-8")

    assert r2.status == "approved_applied"
    assert r2.executed is True
    assert 'getExperimentFlag("signup_cta_copy")' in button.read_text(encoding="utf-8")

    assert r3.status == "approved_applied"
    assert r3.executed is True
    assert "enableEvents: true" in sdk_init.read_text(encoding="utf-8")


async def test_approve_live_enable_events_when_target_is_sdk_init(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True)
    sdk_init = src_dir / "client.ts"
    sdk_init.write_text(
        'flagsmith.init({\n  environmentID: "env_1",\n});\n',
        encoding="utf-8",
    )

    store = ApprovalStore()
    store.register_actions(
        "scene-c8",
        [
            ProposedAction(
                action_id="c8-enable-events",
                action_type="enable_events",
                label="Enable Flagsmith events in SDK init",
                description="Set enableEvents: true.",
                target="sdk_init",
                payload={"enable_events": True},
            )
        ],
    )

    rec = await store.approve("c8-enable-events", dry_run=False, workspace_root=tmp_path)
    assert rec.status == "approved_applied"
    assert rec.executed is True
    assert "enableEvents: true" in sdk_init.read_text(encoding="utf-8")


@respx.mock
async def test_approve_live_calls_flagsmith_client_for_hypothesis_and_archive() -> None:
    hyp_route = respx.patch(
        "https://api.flagsmith.com/api/v1/environments/env_1/experiments/101/"
    ).mock(return_value=httpx.Response(200, json={"id": 101}))
    arch_route = respx.patch(
        "https://api.flagsmith.com/api/v1/projects/42/features/7/"
    ).mock(return_value=httpx.Response(200, json={"id": 7, "is_archived": True}))

    store = ApprovalStore()
    store.register_actions("scene-api", _sample_actions())

    async with FlagsmithClient(api_token="pat_123") as client:
        r_hyp = await store.approve(
            "act-hypothesis", dry_run=False, flagsmith_client=client
        )
        r_arch = await store.approve(
            "act-archive", dry_run=False, flagsmith_client=client
        )

    assert hyp_route.called
    assert arch_route.called
    assert r_hyp.status == "approved_applied"
    assert r_hyp.executed is True
    assert r_arch.status == "approved_applied"
    assert r_arch.executed is True


def test_reject_updates_status_and_audit_reason() -> None:
    store = ApprovalStore()
    store.register_actions("scene-1", _sample_actions())

    rec = store.reject("act-rename", reason="Need product owner signoff")
    assert rec.status == "rejected"
    assert rec.executed is False
    assert rec.decided_at is not None
    assert "Need product owner signoff" in rec.audit_message

    with pytest.raises(KeyError):
        store.reject("unknown-id")


async def test_approve_live_python_exposure_and_enable_events(tmp_path: Path) -> None:
    app_py = tmp_path / "app.py"
    app_py.write_text(
        'from flagsmith import Flagsmith\n'
        'client = Flagsmith(environment_key="env_1", enable_events=False)\n'
        'val = client.get_feature_value("signup_cta_copy")\n',
        encoding="utf-8",
    )

    store = ApprovalStore()
    store.register_actions(
        "scene-py",
        [
            ProposedAction(
                action_id="py-events",
                action_type="enable_events",
                label="Enable Python SDK events",
                description="Set enable_events=True",
                target="app.py",
                payload={"file": "app.py", "enable_events": True},
            ),
            ProposedAction(
                action_id="py-exposure",
                action_type="add_exposure_call",
                label="Use Python exposure call",
                description="Switch to get_experiment_flag",
                target="app.py",
                payload={
                    "file": "app.py",
                    "line": 3,
                    "feature_name": "signup_cta_copy",
                    "old_method": "get_feature_value",
                },
            ),
        ],
    )

    await store.approve("py-events", dry_run=False, workspace_root=tmp_path)
    await store.approve("py-exposure", dry_run=False, workspace_root=tmp_path)

    updated = app_py.read_text(encoding="utf-8")
    assert "enable_events=True" in updated
    assert 'get_experiment_flag("signup_cta_copy")' in updated


async def test_failed_live_apply_preserves_pending_state(tmp_path: Path) -> None:
    store = ApprovalStore()
    store.register_actions("scene-fail", _sample_actions()[:1])

    with pytest.raises(FileNotFoundError):
        await store.approve("act-rename", dry_run=False, workspace_root=tmp_path)

    rec = store.get("act-rename")
    assert rec is not None
    assert rec.status == "pending"
    assert rec.executed is False
