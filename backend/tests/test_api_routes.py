"""TDD (RED): Integration tests for FastAPI Flag Health Agent endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_list_scenes_returns_all_replay_scenes() -> None:
    resp = client.get("/svc/api/scenes")
    assert resp.status_code == 200
    data = resp.json()
    scene_ids = {s["id"] for s in data["scenes"]}
    assert {
        "broken-signup",
        "identity-drift",
        "clean-ready",
        "results-inconclusive",
        "results-srm",
        "stale-flags",
    }.issubset(scene_ids)


def test_check_broken_signup_returns_blockers_and_pending_approvals() -> None:
    resp = client.post("/svc/api/check", json={"scene_id": "broken-signup"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["scene_id"] == "broken-signup"
    assert body["source_mode"] == "fixture"
    assert body["report"]["ready_to_launch"] is False
    assert body["report"]["auto_started"] is False
    assert body["report"]["blocker_count"] >= 3
    assert len(body["approvals"]) >= 3
    assert all(a["status"] == "pending" for a in body["approvals"])
    assert body["llm_meta"]["verified"] is True


def test_check_clean_ready_still_never_auto_starts() -> None:
    resp = client.post("/svc/api/check", json={"scene_id": "clean-ready"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["report"]["ready_to_launch"] is True
    assert body["report"]["blocker_count"] == 0
    assert body["report"]["auto_started"] is False


def test_approve_dry_run_logs_audit_entry_without_mutating_files() -> None:
    check_resp = client.post("/svc/api/check", json={"scene_id": "broken-signup"})
    action_id = check_resp.json()["approvals"][0]["action_id"]

    app_resp = client.post(f"/svc/api/approve/{action_id}", json={"dry_run": True})
    assert app_resp.status_code == 200
    record = app_resp.json()
    assert record["status"] == "approved_dry_run"
    assert record["executed"] is False
    assert "DRY-RUN" in record["audit_message"]

    log_resp = client.get("/svc/api/approvals")
    assert log_resp.status_code == 200
    assert any(r["action_id"] == action_id for r in log_resp.json()["records"])


def test_results_endpoint_handles_inconclusive_and_srm_scenes() -> None:
    r_inc = client.post("/svc/api/results", json={"scene_id": "results-inconclusive"})
    assert r_inc.status_code == 200
    inc_body = r_inc.json()
    assert inc_body["report"]["verdict"] == "DO_NOT_SHIP"
    assert inc_body["report"]["safe_to_ship"] is False

    r_srm = client.post("/svc/api/results", json={"scene_id": "results-srm"})
    assert r_srm.status_code == 200
    srm_body = r_srm.json()
    assert srm_body["report"]["verdict"] == "INVALID_SRM"
    assert srm_body["report"]["safe_to_ship"] is False


def test_stale_endpoint_identifies_stale_dead_and_protected_flags() -> None:
    resp = client.post("/svc/api/stale", json={"scene_id": "stale-flags"})
    assert resp.status_code == 200
    body = resp.json()
    report = body["report"]
    assert report["stale_count"] >= 1
    assert report["dead_count"] >= 1
    assert report["protected_count"] >= 1
    assert len(body["approvals"]) >= 2


def test_agent_chat_routes_across_all_three_tools() -> None:
    r1 = client.post(
        "/svc/api/agent/chat",
        json={"message": "Check my signup-button-test before launch", "scene_id": "broken-signup"},
    )
    assert r1.status_code == 200
    assert r1.json()["tool_mode"] == "prelaunch"
    assert r1.json()["prelaunch_report"]["ready_to_launch"] is False

    r2 = client.post(
        "/svc/api/agent/chat",
        json={"message": "Are the pricing Bayesian results safe to ship?", "scene_id": "results-inconclusive"},
    )
    assert r2.status_code == 200
    assert r2.json()["tool_mode"] == "results"
    assert r2.json()["results_report"]["verdict"] == "DO_NOT_SHIP"

    r3 = client.post(
        "/svc/api/agent/chat",
        json={"message": "Find stale dead flags at 100% rollout to archive"},
    )
    assert r3.status_code == 200
    assert r3.json()["tool_mode"] == "stale"
    assert r3.json()["stale_report"]["stale_count"] >= 1


def test_agent_chat_handles_greetings_and_acks_distinctly() -> None:
    r_hi = client.post(
        "/svc/api/agent/chat",
        json={"message": "hi", "scene_id": "broken-signup"},
    )
    assert r_hi.status_code == 200
    b_hi = r_hi.json()
    assert b_hi["tool_used"] == "conversational_guide"
    assert b_hi["llm_meta"]["verified"] is True
    assert "Flag Health Agent" in b_hi["answer"]

    r_ok = client.post(
        "/svc/api/agent/chat",
        json={"message": "ok", "scene_id": "broken-signup"},
    )
    assert r_ok.status_code == 200
    b_ok = r_ok.json()
    assert b_ok["tool_used"] == "conversational_guide"
    assert b_ok["answer"] != b_hi["answer"]
