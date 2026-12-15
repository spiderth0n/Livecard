"""Command line interface: livecard init | render | preview | set-template | refresh | mcp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, actions
from .config import load_config
from .net import NetworkError
from .render import LivecardError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="livecard", description=__doc__)
    p.add_argument("--version", action="version", version="livecard " + __version__)
    p.add_argument("-c", "--config", help="path to livecard.json (default: ./livecard.json)")
    p.add_argument("-u", "--username", help="GitHub username (overrides config)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init", help="create livecard.json and README.tpl.md")
    s.add_argument("--workflow", action="store_true", help="also write the Actions workflow")
    s.add_argument("--force", action="store_true", help="overwrite existing files")

    s = sub.add_parser("render", help="fetch live data and write README.md + SVG cards")
    s.add_argument("--offline", action="store_true", help="use cached data, no network")
    s.add_argument("--dry-run", action="store_true", help="print the README, write nothing")
    s.add_argument("--check", action="store_true",
                   help="exit 1 if the generated files differ from what is on disk")
    s.add_argument("--feed", help="RSS/Atom feed URL (overrides config)")

    s = sub.add_parser("preview", help="serve the responsive PWA preview/editor")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--open", action="store_true", help="open a browser tab")

    s = sub.add_parser("set-template", help="replace README.tpl.md")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", help="read the template from this file")
    g.add_argument("--text", help="template text")

    sub.add_parser("refresh", help="fetch live stats into the cache (.livecard/data.json)")
    sub.add_parser("mcp", help="run the MCP server on stdio")
    return p


def _config(args: argparse.Namespace):
    cfg = load_config(args.config)
    if args.username:
        cfg.username = args.username
    if getattr(args, "feed", None):
        cfg.feed = args.feed
    return cfg


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except (LivecardError, NetworkError) as exc:
        print(f"livecard: error: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    if args.command == "mcp":
        from .mcp_server import main as mcp_main

        return mcp_main()
    cfg = _config(args)
    if args.command == "init":
        created = actions.init_project(cfg, workflow=args.workflow, force=args.force)
        print("created: " + (", ".join(created) if created else "nothing (files exist)"))
        return 0
    if args.command == "render":
        write = not (args.dry_run or args.check)
        out = actions.render_readme(cfg, offline=args.offline, write=write)
        if args.dry_run:
            print(out["markdown"], end="")
            return 0
        s = out["summary"]
        for warning in s["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
        if s["unknown_placeholders"]:
            print("warning: unknown placeholders: " + ", ".join(s["unknown_placeholders"]),
                  file=sys.stderr)
        if args.check:
            if out["changed_files"]:
                print("out of date: " + ", ".join(out["changed_files"]))
                return 1
            print("up to date")
            return 0
        changed = out["changed_files"]
        print(f"rendered {out['output']} for @{s['username']} "
              f"({s['stars']} stars, {s['public_repos']} repos); "
              + (f"updated: {', '.join(changed)}" if changed else "no changes"))
        return 0
    if args.command == "preview":
        from .preview import serve

        return serve(cfg, args.host, args.port, open_browser=args.open)
    if args.command == "set-template":
        text = Path(args.file).read_text(encoding="utf-8") if args.file else args.text
        print(json.dumps(actions.set_template(cfg, text=text), indent=2))
        return 0
    if args.command == "refresh":
        print(json.dumps(actions.refresh_stats(cfg), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
