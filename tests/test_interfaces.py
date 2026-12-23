"""CLI, MCP server (in-process and over real stdio) and the preview server."""

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest
from conftest import fake_get

from livecard import cli, net
from livecard import mcp_server as mcp
from livecard import preview as pv
from livecard.config import Config


def cfg_for(tmp_path) -> Config:
    return Config(username="me", root=tmp_path.resolve())


# --- CLI ----------------------------------------------------------------------
def test_cli_init_render_check(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(net, "http_get", fake_get())
    assert cli.main(["-u", "me", "init", "--workflow"]) == 0
    assert cli.main(["-u", "me", "render"]) == 0
    assert "rendered README.md for @me" in capsys.readouterr().out
    assert (tmp_path / "cards/stats.svg").exists()
    assert cli.main(["-u", "me", "render", "--offline", "--check"]) == 0
    (tmp_path / "README.md").write_text("tampered")
    assert cli.main(["-u", "me", "render", "--offline", "--check"]) == 1
    assert (tmp_path / "README.md").read_text() == "tampered"  # --check never writes
    assert cli.main(["-u", "me", "render", "--offline", "--dry-run"]) == 0
    assert "Hi, I'm Me Myself" in capsys.readouterr().out


def test_cli_errors_exit_2(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LIVECARD_USERNAME", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY_OWNER", raising=False)
    monkeypatch.delenv("GITHUB_ACTOR", raising=False)
    assert cli.main(["render"]) == 2
    assert "no GitHub username" in capsys.readouterr().err


def test_cli_set_template_and_refresh(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(net, "http_get", fake_get())
    assert cli.main(["-u", "me", "set-template", "--text", "Yo {{name}}"]) == 0
    assert (tmp_path / "README.tpl.md").read_text() == "Yo {{name}}"
    capsys.readouterr()
    assert cli.main(["-u", "me", "refresh"]) == 0
    assert json.loads(capsys.readouterr().out)["stars"] == 15


# --- MCP ----------------------------------------------------------------------
def rpc(method, params=None, mid=1):
    return {"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}


def test_mcp_initialize_and_list():
    init = mcp.handle(rpc("initialize"))
    assert init["result"]["serverInfo"]["name"] == "livecard"
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = [t["name"] for t in mcp.handle(rpc("tools/list"))["result"]["tools"]]
    assert names == ["render_readme", "preview", "set_template", "refresh_stats"]
    assert mcp.handle(rpc("nope"))["error"]["code"] == -32601
    assert mcp.handle(rpc("tools/call", {"name": "zzz"}))["error"]["code"] == -32602


def call(name, args=None):
    res = mcp.handle(rpc("tools/call", {"name": name, "arguments": args or {}}))["result"]
    return res["isError"], json.loads(res["content"][0]["text"]) if not res["isError"] else (
        res["content"][0]["text"])


def test_mcp_tools_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECARD_HOME", str(tmp_path))
    # CI sets these; the default username must still fall back to the sample "octocat".
    monkeypatch.delenv("LIVECARD_USERNAME", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY_OWNER", raising=False)
    monkeypatch.delenv("GITHUB_ACTOR", raising=False)
    monkeypatch.setattr(net, "http_get", fake_get())
    err, out = call("set_template", {"template": "{{name}}: {{stars}} stars {{zzz}}"})
    assert not err and out["unknown_placeholders"] == ["zzz"]
    err, out = call("preview", {"include_cards": True})
    assert not err and out["summary"]["username"] == "octocat"
    assert "stats.svg" in "".join(out["cards"])
    err, out = call("refresh_stats", {"username": "me"})
    assert not err and out["stars"] == 15
    err, out = call("render_readme", {"username": "me", "offline": True})
    assert not err and out["markdown"] == "Me Myself: 15 stars\n"
    assert (tmp_path / "README.md").read_text() == "Me Myself: 15 stars\n"
    err, out = call("render_readme", {"username": "me", "offline": True, "write": False})
    assert out["changed_files"] == []


def test_mcp_tool_errors_are_results(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECARD_HOME", str(tmp_path))
    err, text = call("render_readme", {"offline": True, "username": "me"})
    assert err and "refresh" in text


def test_mcp_over_real_stdio(tmp_path):
    msgs = [rpc("initialize", mid=1), {"jsonrpc": "2.0", "method": "notifications/initialized"},
            rpc("tools/list", mid=2),
            rpc("tools/call", {"name": "preview", "arguments": {"template": "{{stars}}"}}, 3)]
    proc = subprocess.run(
        [sys.executable, "-m", "livecard.mcp_server"],
        input="\n".join(map(json.dumps, msgs)) + "\n",
        capture_output=True, text=True, timeout=30, cwd=tmp_path,
        env={"PATH": "", "LIVECARD_HOME": str(tmp_path), "LIVECARD_USERNAME": "me"},
    )
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    assert [x["id"] for x in lines] == [1, 2, 3]
    assert len(lines[1]["result"]["tools"]) == 4
    assert json.loads(lines[2]["result"]["content"][0]["text"])["markdown"] == "342\n"


# --- preview server -----------------------------------------------------------
@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get())
    srv = pv.make_server(cfg_for(tmp_path), "127.0.0.1", 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path
    srv.shutdown()
    srv.server_close()


def http(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", **(headers or {})} if data else (headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_preview_serves_pwa_assets(server):
    base, _ = server
    status, headers, body = http("GET", base + "/")
    assert status == 200 and b"viewport" in body and b"manifest.webmanifest" in body
    status, headers, body = http("GET", base + "/manifest.webmanifest")
    assert headers["Content-Type"] == "application/manifest+json"
    assert {i["sizes"] for i in json.loads(body)["icons"]} >= {"192x192", "512x512"}
    assert http("GET", base + "/sw.js")[1]["Content-Type"] == "text/javascript"
    assert http("GET", base + "/icons/icon-192.png")[2].startswith(b"\x89PNG")
    assert http("GET", base + "/../pyproject.toml")[0] == 404
    assert http("GET", base + "/livecard.json")[0] == 404


def test_preview_api(server):
    base, root = server
    status, _, body = http("GET", base + "/api/state")
    state = json.loads(body)
    assert status == 200 and state["sample"] and "cards/stats.svg" in state["cards"]
    status, _, body = http("POST", base + "/api/render", {"template": "# {{name}}"})
    assert json.loads(body)["markdown"] == "# me\n"
    assert not (root / "README.tpl.md").exists()  # render never saves
    status, _, body = http("PUT", base + "/api/template", {"template": "saved {{stars}}"})
    assert status == 200 and (root / "README.tpl.md").read_text() == "saved {{stars}}"
    status, _, body = http("POST", base + "/api/refresh", {})
    st = json.loads(body)
    assert status == 200 and not st["sample"] and st["markdown"] == "saved 15\n"


def test_preview_rejects_cross_origin_and_non_json(server):
    base, root = server
    status, *_ = http("PUT", base + "/api/template", {"template": "evil"},
                      {"Origin": "http://evil.example"})
    assert status == 403 and not (root / "README.tpl.md").exists()
    req = urllib.request.Request(base + "/api/template", data=b"template=x", method="PUT",
                                 headers={"Content-Type": "text/plain"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req, timeout=10)
    assert exc.value.code == 415


# --- PWA static checks --------------------------------------------------------
def test_pwa_files_are_complete():
    from importlib import resources

    web = resources.files("livecard").joinpath("web")
    html = web.joinpath("index.html").read_text()
    assert 'name="viewport"' in html and "width=device-width" in html
    css = web.joinpath("style.css").read_text()
    assert "@media (min-width: 900px)" in css and "prefers-color-scheme" in css
    sw = web.joinpath("sw.js").read_text()
    assert "addEventListener(\"fetch\"" in sw and "index.html" in sw
    assert "serviceWorker" in web.joinpath("app.js").read_text()
    for icon in ("icon-192.png", "icon-512.png", "icon.svg"):
        assert web.joinpath("icons").joinpath(icon).is_file()
