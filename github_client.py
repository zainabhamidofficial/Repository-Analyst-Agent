"""Small, unauthenticated GitHub REST client with a 10-minute cache."""
import base64
import re
import time

import requests

API = "https://api.github.com/repos"
_cache: dict[str, tuple[float, dict]] = {}


class GitHubError(Exception):
    pass


def parse_repo_url(url: str) -> tuple[str, str]:
    match = re.fullmatch(
        r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?(?:[/?#].*)?",
        url.strip(),
    )
    if not match or match[2] in {".", ".."}:
        raise GitHubError("Enter a URL like https://github.com/owner/repository")
    return match[1], match[2]


def _get(path: str) -> dict:
    hit = _cache.get(path)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        r = requests.get(f"{API}/{path}", timeout=15, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "RepoPilot-AI"})
    except requests.RequestException as exc:
        raise GitHubError("Could not reach GitHub. Try again.") from exc
    if r.status_code == 404:
        raise GitHubError("Not found: the repository is private or missing, or has no README.")
    if r.status_code in (403, 429):
        raise GitHubError("GitHub rate limit reached (60 requests/hour per IP without a token). Try later.")
    if not r.ok:
        raise GitHubError(f"GitHub returned HTTP {r.status_code}.")
    _cache[path] = (time.time(), r.json())
    return _cache[path][1]


def repo_info(owner: str, repo: str) -> dict:
    d = _get(f"{owner}/{repo}")
    return {"name": d["full_name"], "description": d.get("description") or "No description",
            "owner": d["owner"]["login"], "stars": d["stargazers_count"],
            "forks": d["forks_count"], "open_issues_and_prs": d["open_issues_count"]}


def languages(owner: str, repo: str) -> dict[str, int]:
    return _get(f"{owner}/{repo}/languages")


def readme(owner: str, repo: str) -> str:
    content = _get(f"{owner}/{repo}/readme").get("content", "")
    return base64.b64decode(content).decode("utf-8", errors="replace")
