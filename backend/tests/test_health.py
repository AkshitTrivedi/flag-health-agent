"""TDD (RED): Health endpoint contract tests for Milestone 0."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_svc_api_health_returns_ok_and_runtime_info() -> None:
    response = client.get("/svc/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "flag-health-agent"
    assert data["python_version"].startswith("3.13")
    assert "dependencies" in data
    assert "flagsmith_configured" in data["dependencies"]
    assert "llm_configured" in data["dependencies"]
