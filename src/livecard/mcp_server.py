"""MCP server (stdio, newline-delimited JSON-RPC 2.0) exposing Livecard's core actions.

Tools: render_readme, preview, set_template, refresh_stats.
The project directory is `LIVECARD_HOME` (default: current directory).
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from . import __version__, actions
from .config import load_config
from .net import NetworkError
from .render import LivecardError

PROTOCOL_VERSION = "2024-11-05"

_USERNAME = {"type": "string", "description": "GitHub username (defaults to livecard.json)"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "render_readme",
        "description": "Fetch live GitHub stats (and RSS posts), render README.md and the SVG "
                       "cards from the template, and write them to the project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "username": _USERNAME,
                "offline": {"type": "boolean", "description": "Use cached stats, no network",
                            "default": False},
                "write": {"type": "boolean", "description": "Write files (false = dry run)",
                          "default": True},
            },
        },
    },
    {
        "name": "preview",
        "description": "Render the README (optionally from an unsaved template) without writing "
                       "files. Uses cached stats, or sample data if nothing is cached.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string", "description": "Template text to try out"},
                "include_cards": {"type": "boolean", "default": False,
                                  "description": "Also return the SVG card sources"},
            },
        },
    },
    {
        "name": "set_template",
        "description": "Replace the README template (README.tpl.md) with new text or with a "
                       "file inside the project. Reports unknown placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string", "description": "Template text"},
                "path": {"type": "string", "description": "Project-relative template file"},
            },
        },
    },
    {
        "name": "refresh_stats",
        "description": "Fetch live GitHub stats and RSS posts into the local cache without "
                       "touching README.md.",
        "inputSchema": {"type": "object", "properties": {"username": _USERNAME}},
    },
]


def _cfg(args: dict):
    cfg = load_config(root=os.environ.get("LIVECARD_HOME") or os.getcwd())
    if args.get("username"):
        cfg.username = str(args["username"])
    return cfg


def call_tool(name: str, args: dict) -> Any:
    cfg = _cfg(args)
    if name == "render_readme":
        return actions.render_readme(
            cfg, offline=bool(args.get("offline", False)), write=bool(args.get("write", True))
        )
    if name == "preview":
        result = actions.preview(cfg, template=args.get("template"))
        out = {"markdown": result.markdown, "summary": actions.summary(result)}
        if args.get("include_cards"):
            out["cards"] = result.cards
        return out
    if name == "set_template":
        return actions.set_template(cfg, text=args.get("template"), path=args.get("path"))
    if name == "refresh_stats":
        return actions.refresh_stats(cfg)
    raise KeyError(name)


def handle(msg: dict) -> dict | None:
    """Handle one JSON-RPC message; returns the response, or None for notifications."""
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:
        return None  # notification (e.g. notifications/initialized)

    def ok(result: Any) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code: int, text: str) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}

    if method == "initialize":
        return ok({
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "livecard", "version": __version__},
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        if name not in {t["name"] for t in TOOLS}:
            return err(-32602, f"unknown tool: {name}")
        try:
            result = call_tool(name, params.get("arguments") or {})
            text = json.dumps(result, indent=2, ensure_ascii=False)
            return ok({"content": [{"type": "text", "text": text}], "isError": False})
        except (LivecardError, NetworkError, ValueError, OSError) as exc:
            return ok({"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True})
    return err(-32601, f"method not found: {method}")


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
