"""Render pipeline: collect data, build the template context, write README + SVG cards."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import github, net, rss, svg, template
from .config import Config
from .default_template import DEFAULT_TEMPLATE


class LivecardError(RuntimeError):
    """A user-facing error (bad config, missing cache, ...)."""


@dataclass
class RenderResult:
    markdown: str
    cards: dict[str, str]  # path relative to the output file, e.g. "cards/stats.svg"
    data: dict
    unknown: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def sample_data(username: str = "octocat") -> dict:
    """Deterministic demo data used by the preview when no cache exists."""
    base = "https://github.com/" + username
    return {
        "username": username,
        "name": username,
        "bio": "Building things in public.",
        "avatar_url": "",
        "html_url": base,
        "followers": 128,
        "following": 12,
        "public_repos": 24,
        "stars": 342,
        "forks": 57,
        "languages": [
            {"name": "Python", "percent": 46.0, "color": "#3572A5", "size": 460},
            {"name": "TypeScript", "percent": 28.0, "color": "#3178c6", "size": 280},
            {"name": "Go", "percent": 14.0, "color": "#00ADD8", "size": 140},
            {"name": "Shell", "percent": 12.0, "color": "#89e051", "size": 120},
        ],
        "repos": [
            {"name": "awesome-project", "url": base + "/awesome-project",
             "description": "A sample project.", "stars": 210, "forks": 30, "language": "Python"},
            {"name": "dotfiles", "url": base + "/dotfiles",
             "description": "My setup.", "stars": 40, "forks": 5, "language": "Shell"},
        ],
        "activity": [
            {"type": "PushEvent", "text": "Pushed 3 commits to",
             "repo": username + "/awesome-project",
             "url": base + "/awesome-project", "date": "2026-01-01",
             "line": f"Pushed 3 commits to [{username}/awesome-project]({base}/awesome-project)"},
        ],
        "posts": [
            {"title": "Hello, world", "url": "https://example.com/hello", "date": "2026-01-01",
             "summary": "A first post."},
        ],
        "updated_at": "2026-01-01",
        "sample": True,
        "warnings": [],
    }


def load_template(cfg: Config) -> str:
    path = cfg.path(cfg.template)
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return DEFAULT_TEMPLATE


def cache_path(cfg: Config) -> Path:
    return cfg.path(cfg.data_file)


def save_cache(cfg: Config, data: dict) -> None:
    p = cache_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_cache(cfg: Config) -> dict | None:
    p = cache_path(cfg)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def fetch_data(cfg: Config, token: str | None = None) -> dict:
    """Live data: GitHub stats plus optional RSS posts. Feed failures become warnings."""
    if not cfg.username:
        raise LivecardError("no GitHub username: set it in livecard.json or pass --username")
    token = token or github.token_from_env()
    try:
        data = github.collect_stats(cfg.username, token, cfg.max_repos, cfg.max_activity)
    except net.NetworkError as exc:
        raise LivecardError(f"could not fetch GitHub stats: {exc}") from exc
    data["posts"] = []
    if cfg.feed:
        try:
            data["posts"] = rss.fetch_posts(cfg.feed, cfg.max_posts)
        except (net.NetworkError, ValueError) as exc:
            data["warnings"].append(f"feed unavailable: {exc}")
    data["updated_at"] = today()
    return data


def get_data(
    cfg: Config, offline: bool = False, allow_sample: bool = False, token: str | None = None
) -> dict:
    """Offline: cache (or sample if allowed). Online: fetch live and refresh the cache."""
    if offline:
        data = load_cache(cfg)
        if data is None:
            if allow_sample:
                return sample_data(cfg.username or "octocat")
            raise LivecardError(
                f"no cached data at {cfg.data_file}; run 'livecard refresh' first"
            )
        return data
    data = fetch_data(cfg, token)
    save_cache(cfg, data)
    return data


def _bullets(lines: list[str]) -> str:
    return "\n".join("- " + line for line in lines) if lines else "_Nothing to show yet._"


def build_context(data: dict, cfg: Config) -> dict:
    prefix = PurePosixPath(cfg.cards_dir).as_posix()
    langs = data.get("languages") or []
    repos = data.get("repos") or []
    posts = data.get("posts") or []
    activity = data.get("activity") or []
    ctx = {k: v for k, v in data.items() if not isinstance(v, (list, dict))}
    ctx.update(
        {
            "cards_path": prefix,
            "stats_card": f"![GitHub stats]({prefix}/stats.svg)",
            "languages_card": f"![Top languages]({prefix}/languages.svg)",
            "languages": langs,
            "repos": repos,
            "posts": posts,
            "activity": activity,
            "languages_inline": ", ".join(f"{x['name']} {x['percent']}%" for x in langs) or "n/a",
            "top_languages": _bullets([f"**{x['name']}**: {x['percent']}%" for x in langs]),
            "top_repos": _bullets(
                [
                    f"[**{r['name']}**]({r['url']}) ⭐ {r['stars']}"
                    + (f": {r['description']}" if r["description"] else "")
                    for r in repos
                ]
            ),
            "recent_activity": _bullets([a["line"] for a in activity]),
            "latest_posts": _bullets(
                [f"[{p['title']}]({p['url']})" + (f" ({p['date']})" if p["date"] else "")
                 for p in posts]
            ),
        }
    )
    ctx.setdefault("updated_at", today())
    return ctx


def render_cards(data: dict, cfg: Config) -> dict[str, str]:
    prefix = PurePosixPath(cfg.cards_dir).as_posix()
    return {
        f"{prefix}/stats.svg": svg.stats_card(data, cfg.theme),
        f"{prefix}/languages.svg": svg.languages_card(data, cfg.theme),
    }


def render_markdown(tpl: str, data: dict, cfg: Config) -> tuple[str, list[str]]:
    ctx = build_context(data, cfg)
    unknown = template.find_unknown(tpl, ctx)
    return template.render(tpl, ctx).rstrip() + "\n", unknown


def render_all(cfg: Config, data: dict, tpl: str | None = None) -> RenderResult:
    tpl = load_template(cfg) if tpl is None else tpl
    markdown, unknown = render_markdown(tpl, data, cfg)
    return RenderResult(
        markdown=markdown,
        cards=render_cards(data, cfg),
        data=data,
        unknown=unknown,
        warnings=list(data.get("warnings") or []),
    )


def _targets(cfg: Config, result: RenderResult) -> dict[Path, str]:
    out = cfg.path(cfg.output)
    targets = {out: result.markdown}
    for rel, content in result.cards.items():
        targets[(out.parent / rel).resolve()] = content
    return targets


def _label(cfg: Config, path: Path) -> str:
    try:
        return path.relative_to(cfg.root).as_posix()
    except ValueError:
        return str(path)


def write_outputs(cfg: Config, result: RenderResult) -> list[str]:
    """Write README and cards. Returns the files whose content changed."""
    changed: list[str] = []
    for path, content in _targets(cfg, result).items():
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        changed.append(_label(cfg, path))
    return changed


def would_change(cfg: Config, result: RenderResult) -> list[str]:
    return [
        _label(cfg, p)
        for p, content in _targets(cfg, result).items()
        if not p.is_file() or p.read_text(encoding="utf-8") != content
    ]
