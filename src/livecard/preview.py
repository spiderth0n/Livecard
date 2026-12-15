"""Preview server: serves the PWA and a small JSON API (stdlib http.server)."""

from __future__ import annotations

import json
import mimetypes
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import urlparse

from . import actions
from . import render as R
from .config import Config
from .net import NetworkError

MAX_BODY = 400_000
ASSETS = {"index.html", "app.js", "style.css", "sw.js", "manifest.webmanifest",
          "icons/icon-192.png", "icons/icon-512.png", "icons/icon.svg"}


def make_state(cfg: Config, template: str | None = None) -> dict:
    tpl = R.load_template(cfg) if template is None else template
    result = actions.preview(cfg, template=tpl)
    return {
        "username": cfg.username,
        "template": tpl,
        "markdown": result.markdown,
        "cards": result.cards,
        "sample": bool(result.data.get("sample")),
        "updated_at": result.data.get("updated_at", ""),
        "unknown": result.unknown,
        "warnings": result.warnings,
    }


def read_asset(name: str) -> tuple[bytes, str] | None:
    if name not in ASSETS:
        return None
    node = resources.files("livecard").joinpath("web")
    for part in name.split("/"):
        node = node.joinpath(part)
    if not node.is_file():
        return None
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    if name.endswith(".webmanifest"):
        ctype = "application/manifest+json"
    elif name.endswith(".js"):
        ctype = "text/javascript"
    return node.read_bytes(), ctype


def make_handler(cfg: Config) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "livecard-preview"

        def log_message(self, fmt, *args):  # keep the console quiet
            return

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json; charset=utf-8")

        def _body(self) -> dict | None:
            origin = self.headers.get("Origin")
            if origin is not None and urlparse(origin).netloc != self.headers.get("Host"):
                self._json(403, {"error": "cross-origin request refused"})
                return None
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                self._json(415, {"error": "send application/json"})
                return None
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._json(413, {"error": "body too large"})
                return None
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid JSON"})
                return None
            return data if isinstance(data, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/api/state":
                try:
                    self._json(200, make_state(cfg))
                except R.LivecardError as exc:
                    self._json(500, {"error": str(exc)})
                return
            if path == "/healthz":
                self._json(200, {"ok": True})
                return
            asset = read_asset("index.html" if path == "/" else path.lstrip("/"))
            if asset is None:
                self._json(404, {"error": "not found"})
                return
            self._send(200, asset[0], asset[1])

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._body()
            if body is None:
                return
            try:
                if path == "/api/render":
                    self._json(200, make_state(cfg, str(body.get("template", ""))))
                elif path == "/api/refresh":
                    actions.refresh_stats(cfg)
                    self._json(200, make_state(cfg))
                else:
                    self._json(404, {"error": "not found"})
            except (R.LivecardError, NetworkError) as exc:
                self._json(502 if isinstance(exc, NetworkError) else 400, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/api/template":
                self._json(404, {"error": "not found"})
                return
            body = self._body()
            if body is None:
                return
            try:
                res = actions.set_template(cfg, text=str(body.get("template", "")))
                self._json(200, {**make_state(cfg), "saved": res})
            except R.LivecardError as exc:
                self._json(400, {"error": str(exc)})

    return Handler


def make_server(cfg: Config, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(cfg))


def serve(cfg: Config, host: str, port: int, open_browser: bool = False) -> int:
    server = make_server(cfg, host, port)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"Livecard preview on {url}  (Ctrl+C to stop)")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("note: the editor can overwrite your template; only expose it on trusted networks")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
