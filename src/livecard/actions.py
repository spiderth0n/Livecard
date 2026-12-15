"""Core actions shared by the CLI, the MCP server and the preview server."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from . import render as R
from .config import Config, save_config
from .default_template import DEFAULT_TEMPLATE

MAX_TEMPLATE_BYTES = 200_000


def summary(result: R.RenderResult) -> dict:
    d = result.data
    return {
        "username": d.get("username"),
        "stars": d.get("stars"),
        "public_repos": d.get("public_repos"),
        "followers": d.get("followers"),
        "languages": [x["name"] for x in d.get("languages", [])],
        "posts": len(d.get("posts", [])),
        "unknown_placeholders": result.unknown,
        "warnings": result.warnings,
    }


def render_readme(
    cfg: Config, offline: bool = False, write: bool = True, token: str | None = None
) -> dict:
    """Fetch live data (or use the cache), render README + cards and optionally write them."""
    data = R.get_data(cfg, offline=offline, token=token)
    result = R.render_all(cfg, data)
    changed = R.write_outputs(cfg, result) if write else R.would_change(cfg, result)
    return {
        "written": write,
        "changed_files": changed,
        "output": cfg.output,
        "summary": summary(result),
        "markdown": result.markdown,
    }


def preview(cfg: Config, template: str | None = None, offline: bool = True) -> R.RenderResult:
    """Render without writing anything. Falls back to sample data when no cache exists."""
    data = R.get_data(cfg, offline=offline, allow_sample=True)
    return R.render_all(cfg, data, template)


def set_template(cfg: Config, text: str | None = None, path: str | None = None) -> dict:
    """Replace the template file with `text` or the contents of `path` (inside the project)."""
    if (text is None) == (path is None):
        raise R.LivecardError("provide exactly one of: text, path")
    if path is not None:
        src = Path(path)
        src = (src if src.is_absolute() else cfg.root / src).resolve()
        if cfg.root not in src.parents:
            raise R.LivecardError("template path must be inside the project directory")
        if not src.is_file():
            raise R.LivecardError(f"template file not found: {path}")
        text = src.read_text(encoding="utf-8")
    assert text is not None
    if len(text.encode("utf-8")) > MAX_TEMPLATE_BYTES:
        raise R.LivecardError("template too large (200 KB limit)")
    target = cfg.path(cfg.template)
    if cfg.root not in target.parents:
        raise R.LivecardError("template setting points outside the project directory")
    target.write_text(text, encoding="utf-8")
    data = R.load_cache(cfg) or R.sample_data(cfg.username or "octocat")
    _, unknown = R.render_markdown(text, data, cfg)
    return {"template": cfg.template, "bytes": len(text.encode("utf-8")),
            "unknown_placeholders": unknown}


def refresh_stats(cfg: Config, token: str | None = None) -> dict:
    """Fetch live GitHub stats (and feed posts) and store them in the cache."""
    data = R.fetch_data(cfg, token)
    R.save_cache(cfg, data)
    return {
        "cache": cfg.data_file,
        "username": data["username"],
        "public_repos": data["public_repos"],
        "stars": data["stars"],
        "followers": data["followers"],
        "languages": [x["name"] for x in data["languages"]],
        "recent_activity": len(data["activity"]),
        "posts": len(data["posts"]),
        "warnings": data["warnings"],
        "updated_at": data["updated_at"],
    }


def workflow_text() -> str:
    return resources.files("livecard").joinpath("data/profile-workflow.yml").read_text("utf-8")


def init_project(cfg: Config, workflow: bool = False, force: bool = False) -> list[str]:
    """Create livecard.json, README.tpl.md and optionally the Actions workflow."""
    created: list[str] = []
    if force or not (cfg.root / "livecard.json").exists():
        save_config(cfg)
        created.append("livecard.json")
    tpl = cfg.path(cfg.template)
    if force or not tpl.exists():
        tpl.write_text(DEFAULT_TEMPLATE, encoding="utf-8")
        created.append(cfg.template)
    if workflow:
        wf = cfg.root / ".github" / "workflows" / "livecard.yml"
        if force or not wf.exists():
            wf.parent.mkdir(parents=True, exist_ok=True)
            wf.write_text(workflow_text(), encoding="utf-8")
            created.append(".github/workflows/livecard.yml")
    return created
