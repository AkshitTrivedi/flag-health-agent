from __future__ import annotations

import httpx
import pytest

from agent.github_pr import GitHubPRError, create_fix_pull_request


@pytest.mark.asyncio
async def test_create_fix_pull_request_creates_branch_commit_and_pr() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "abc123"}})
        if request.method == "POST" and request.url.path.endswith("/git/refs"):
            return httpx.Response(201, json={"ref": "refs/heads/fix/flag-health-1"})
        if request.method == "GET" and "/contents/" in request.url.path:
            return httpx.Response(200, json={"sha": "file-sha-1"})
        if request.method == "PUT" and "/contents/" in request.url.path:
            return httpx.Response(200, json={"commit": {"sha": "commit-1"}})
        if request.method == "POST" and request.url.path.endswith("/pulls"):
            return httpx.Response(
                201,
                json={"html_url": "https://github.com/AkshitTrivedi/flag-health-agent/pull/1"},
            )
        return httpx.Response(404, json={"message": "Not found"})

    pr_url = await create_fix_pull_request(
        token="ghp_test",
        repo="AkshitTrivedi/flag-health-agent",
        file_path="demo_app/broken_checkout/src/signupHandler.ts",
        new_content='trackEvent("signup_completed");',
        title="fix: rename signup_complete to signup_completed",
        body="Approved via Flag Health Agent.",
        transport=httpx.MockTransport(handler),
    )

    assert pr_url == "https://github.com/AkshitTrivedi/flag-health-agent/pull/1"
    assert [m for m, _ in calls] == ["GET", "POST", "GET", "PUT", "POST"]


@pytest.mark.asyncio
async def test_create_fix_pull_request_raises_on_api_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "Forbidden"})

    with pytest.raises(GitHubPRError):
        await create_fix_pull_request(
            token="bad",
            repo="AkshitTrivedi/flag-health-agent",
            file_path="demo_app/broken_checkout/src/signupHandler.ts",
            new_content="x",
            title="fix",
            body="body",
            transport=httpx.MockTransport(handler),
        )
