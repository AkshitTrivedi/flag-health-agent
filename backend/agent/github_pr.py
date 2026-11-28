"""Create GitHub Pull Requests for human-approved Flag Health Agent code fixes."""

from __future__ import annotations

import base64
import time
from typing import Any

import httpx


class GitHubPRError(Exception):
    """Raised when creating a GitHub Pull Request fails."""


async def create_fix_pull_request(
    *,
    token: str,
    repo: str,
    file_path: str,
    new_content: str,
    title: str,
    body: str,
    base_branch: str = "main",
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Create a branch, commit updated file content, and open a GitHub PR."""
    clean_path = file_path.lstrip("/")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    branch_name = f"fix/flag-health-{int(time.time())}"

    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        headers=headers,
        timeout=20.0,
        transport=transport,
    ) as client:
        ref_resp = await client.get(f"/repos/{repo}/git/ref/heads/{base_branch}")
        if ref_resp.status_code >= 400:
            raise GitHubPRError(f"Failed to read base branch: {ref_resp.text}")
        base_sha = ref_resp.json()["object"]["sha"]

        create_ref = await client.post(
            f"/repos/{repo}/git/refs",
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
        )
        if create_ref.status_code >= 400:
            raise GitHubPRError(f"Failed to create branch: {create_ref.text}")

        file_resp = await client.get(
            f"/repos/{repo}/contents/{clean_path}",
            params={"ref": base_branch},
        )
        if file_resp.status_code >= 400:
            raise GitHubPRError(f"Failed to read {clean_path}: {file_resp.text}")
        file_sha = file_resp.json()["sha"]

        encoded = base64.b64encode(new_content.encode("utf-8")).decode("ascii")
        put_resp = await client.put(
            f"/repos/{repo}/contents/{clean_path}",
            json={
                "message": title,
                "content": encoded,
                "sha": file_sha,
                "branch": branch_name,
            },
        )
        if put_resp.status_code >= 400:
            raise GitHubPRError(f"Failed to commit {clean_path}: {put_resp.text}")

        pr_resp = await client.post(
            f"/repos/{repo}/pulls",
            json={
                "title": title,
                "body": body,
                "head": branch_name,
                "base": base_branch,
            },
        )
        if pr_resp.status_code >= 400:
            raise GitHubPRError(f"Failed to open PR: {pr_resp.text}")

        data: dict[str, Any] = pr_resp.json()
        return str(data["html_url"])
