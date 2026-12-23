"""GitHub REST API client for opening Pull Requests with generated Terraform."""

from __future__ import annotations

import base64
import os
import re
from datetime import datetime, timezone
import httpx

GITHUB_API = "https://api.github.com"


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:32] or "infra-change").strip("-")


def create_pull_request(
    files: dict[str, str],
    title: str,
    description: str,
    base_branch: str = "main",
) -> dict:
    """Create a branch, commit generated .tf files under generated-infra/, and open a PR."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPO", "bibinsabu/gcp-infra-agent").strip()

    if not token:
        return {"success": False, "error": "GITHUB_TOKEN is not configured."}

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    slug = _slugify(title)
    branch = f"infra/{slug}-{ts}"
    folder = f"generated-infra/{slug}-{ts}"

    with httpx.Client(timeout=30.0) as client:
        # 1. Get base branch SHA
        ref_resp = client.get(
            f"{GITHUB_API}/repos/{repo}/git/ref/heads/{base_branch}",
            headers=headers,
        )
        if ref_resp.status_code != 200:
            return {
                "success": False,
                "error": f"Failed to read branch '{base_branch}': {ref_resp.text}",
            }
        base_sha = ref_resp.json()["object"]["sha"]

        # 2. Create new branch
        branch_resp = client.post(
            f"{GITHUB_API}/repos/{repo}/git/refs",
            headers=headers,
            json={"ref": f"refs/heads/{branch}", "sha": base_sha},
        )
        if branch_resp.status_code not in (200, 201):
            return {
                "success": False,
                "error": f"Failed to create branch '{branch}': {branch_resp.text}",
            }

        # 3. Commit each file
        for filename, content in files.items():
            path = f"{folder}/{filename}"
            encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
            put_resp = client.put(
                f"{GITHUB_API}/repos/{repo}/contents/{path}",
                headers=headers,
                json={
                    "message": f"Add {path} via GCP Infra Agent",
                    "content": encoded,
                    "branch": branch,
                },
            )
            if put_resp.status_code not in (200, 201):
                return {
                    "success": False,
                    "error": f"Failed to commit '{path}': {put_resp.text}",
                }

        # 4. Open Pull Request
        pr_resp = client.post(
            f"{GITHUB_API}/repos/{repo}/pulls",
            headers=headers,
            json={
                "title": f"[Infra Agent] {title}",
                "head": branch,
                "base": base_branch,
                "body": (
                    f"{description}\n\n"
                    f"---\n*Generated and validated by **GCP Infra Agent** "
                    f"under `{folder}/`.*"
                ),
            },
        )
        if pr_resp.status_code not in (200, 201):
            return {
                "success": False,
                "error": f"Failed to create PR: {pr_resp.text}",
            }

        pr_data = pr_resp.json()
        return {
            "success": True,
            "pr_url": pr_data.get("html_url"),
            "pr_number": pr_data.get("number"),
            "branch": branch,
        }
