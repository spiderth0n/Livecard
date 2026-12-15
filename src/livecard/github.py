"""GitHub public API client: profile, repositories, languages and recent activity."""

from __future__ import annotations

import json
import os
from typing import Any

from . import net

API = "https://api.github.com"

LANGUAGE_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Go": "#00ADD8",
    "Rust": "#dea584", "Java": "#b07219", "Kotlin": "#A97BFF", "Swift": "#F05138",
    "C": "#555555", "C++": "#f34b7d", "C#": "#178600", "Ruby": "#701516", "PHP": "#4F5D95",
    "Shell": "#89e051", "HTML": "#e34c26", "CSS": "#563d7c", "Dart": "#00B4AB",
    "Jupyter Notebook": "#DA5B0B", "Lua": "#000080", "Vue": "#41b883", "Dockerfile": "#384d54",
}
DEFAULT_COLOR = "#8b949e"


def token_from_env() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None


def _headers(token: str | None) -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        h["Authorization"] = "Bearer " + token
    return h


def _get_json(path: str, token: str | None) -> Any:
    return json.loads(net.http_get(API + path, headers=_headers(token)))


def fetch_profile(username: str, token: str | None = None) -> dict:
    return _get_json(f"/users/{username}", token)


def fetch_repos(username: str, token: str | None = None, max_pages: int = 5) -> list[dict]:
    repos: list[dict] = []
    for page in range(1, max_pages + 1):
        chunk = _get_json(f"/users/{username}/repos?per_page=100&type=owner&page={page}", token)
        repos.extend(chunk)
        if len(chunk) < 100:
            break
    return repos


def fetch_events(username: str, token: str | None = None) -> list[dict]:
    return _get_json(f"/users/{username}/events/public?per_page=30", token)


def aggregate_languages(repos: list[dict], limit: int = 6) -> list[dict]:
    """Weight each non-fork repo's primary language by repo size (KB, minimum 1)."""
    totals: dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language")
        if not lang or repo.get("fork"):
            continue
        totals[lang] = totals.get(lang, 0) + max(int(repo.get("size") or 0), 1)
    grand = sum(totals.values())
    if not grand:
        return []
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    top = ranked[:limit]
    rest = sum(v for _, v in ranked[limit:])
    if rest:
        top.append(("Other", rest))
    return [
        {
            "name": name,
            "percent": round(size * 100 / grand, 1),
            "color": LANGUAGE_COLORS.get(name, DEFAULT_COLOR),
            "size": size,
        }
        for name, size in top
    ]


def top_repos(repos: list[dict], limit: int = 5) -> list[dict]:
    own = [r for r in repos if not r.get("fork") and not r.get("archived")]
    own.sort(key=lambda r: (-int(r.get("stargazers_count") or 0), r.get("name", "")))
    return [
        {
            "name": r["name"],
            "url": r.get("html_url") or "https://github.com/" + r.get("full_name", r["name"]),
            "description": r.get("description") or "",
            "stars": int(r.get("stargazers_count") or 0),
            "forks": int(r.get("forks_count") or 0),
            "language": r.get("language") or "",
        }
        for r in own[:limit]
    ]


def summarize_events(events: list[dict], limit: int = 5) -> list[dict]:
    """Turn raw public events into short, linkable activity lines."""
    out: list[dict] = []
    for ev in events:
        repo = (ev.get("repo") or {}).get("name", "")
        url = "https://github.com/" + repo if repo else ""
        payload = ev.get("payload") or {}
        kind = ev.get("type", "")
        if kind == "PushEvent":
            n = payload.get("size") or len(payload.get("commits") or []) or 1
            text = f"Pushed {n} commit{'s' if n != 1 else ''} to"
        elif kind == "CreateEvent":
            text = f"Created {payload.get('ref_type', 'repository')} in"
        elif kind == "WatchEvent":
            text = "Starred"
        elif kind == "ForkEvent":
            text = "Forked"
        elif kind == "PullRequestEvent":
            text = f"{str(payload.get('action', 'updated')).capitalize()} a pull request in"
        elif kind == "IssuesEvent":
            text = f"{str(payload.get('action', 'updated')).capitalize()} an issue in"
        elif kind == "IssueCommentEvent":
            text = "Commented on an issue in"
        elif kind == "ReleaseEvent":
            text = "Published a release in"
        else:
            continue
        if not repo:
            continue
        out.append(
            {
                "type": kind,
                "text": text,
                "repo": repo,
                "url": url,
                "date": (ev.get("created_at") or "")[:10],
                "line": f"{text} [{repo}]({url})",
            }
        )
        if len(out) >= limit:
            break
    return out


def collect_stats(
    username: str,
    token: str | None = None,
    max_repos: int = 5,
    max_activity: int = 5,
) -> dict:
    """Fetch everything Livecard needs about `username` (raises NetworkError on failure)."""
    profile = fetch_profile(username, token)
    repos = fetch_repos(username, token)
    warnings: list[str] = []
    try:
        activity = summarize_events(fetch_events(username, token), max_activity)
    except (net.NetworkError, ValueError) as exc:
        activity = []
        warnings.append(f"activity unavailable: {exc}")
    own = [r for r in repos if not r.get("fork")]
    return {
        "username": profile.get("login", username),
        "name": profile.get("name") or profile.get("login", username),
        "bio": profile.get("bio") or "",
        "avatar_url": profile.get("avatar_url", ""),
        "html_url": profile.get("html_url", "https://github.com/" + username),
        "followers": int(profile.get("followers") or 0),
        "following": int(profile.get("following") or 0),
        "public_repos": int(profile.get("public_repos") or len(repos)),
        "stars": sum(int(r.get("stargazers_count") or 0) for r in own),
        "forks": sum(int(r.get("forks_count") or 0) for r in own),
        "languages": aggregate_languages(repos),
        "repos": top_repos(repos, max_repos),
        "activity": activity,
        "warnings": warnings,
    }
