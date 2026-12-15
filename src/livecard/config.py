"""Project configuration (livecard.json)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONFIG_NAME = "livecard.json"


@dataclass
class Config:
    username: str = ""
    template: str = "README.tpl.md"
    output: str = "README.md"
    cards_dir: str = "cards"
    feed: str = ""
    max_repos: int = 5
    max_activity: int = 5
    max_posts: int = 5
    data_file: str = ".livecard/data.json"
    theme: str = "auto"  # auto | light | dark
    root: Path = field(default_factory=Path.cwd, repr=False)

    def path(self, name: str) -> Path:
        """Resolve a config-relative path under the project root."""
        return (self.root / name).resolve()

    def to_json(self) -> dict:
        d = asdict(self)
        d.pop("root", None)
        return d


def default_username() -> str:
    for var in ("LIVECARD_USERNAME", "GITHUB_REPOSITORY_OWNER", "GITHUB_ACTOR"):
        if os.environ.get(var):
            return os.environ[var]
    return ""


def load_config(path: str | Path | None = None, root: str | Path | None = None) -> Config:
    """Load livecard.json from `path` (or `root`/livecard.json). Missing file gives defaults."""
    cfg_path = Path(path) if path else Path(root or Path.cwd()) / CONFIG_NAME
    cfg = Config(root=cfg_path.parent.resolve())
    if cfg_path.is_file():
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        known = {k for k in asdict(cfg) if k != "root"}
        for key, value in raw.items():
            if key in known:
                setattr(cfg, key, value)
    if not cfg.username:
        cfg.username = default_username()
    return cfg


def save_config(cfg: Config) -> Path:
    target = cfg.root / CONFIG_NAME
    target.write_text(json.dumps(cfg.to_json(), indent=2) + "\n", encoding="utf-8")
    return target
