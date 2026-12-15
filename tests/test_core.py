import json
import xml.etree.ElementTree as ET

import pytest
from conftest import ATOM, EVENTS, REPOS, RSS, fake_get

from livecard import actions, github, net, rss, svg, template
from livecard import render as R
from livecard.config import Config, load_config, save_config


def make_cfg(tmp_path, **kw) -> Config:
    return Config(username="me", root=tmp_path.resolve(), **kw)


# --- template engine ---------------------------------------------------------
def test_template_vars_each_if():
    tpl = "{{a}}|{{#each xs}}[{{n}}:{{index}}]{{/each}}|{{#if on}}Y{{/if}}{{#if off}}N{{/if}}"
    out = template.render(tpl, {"a": 1, "xs": [{"n": "p"}, {"n": "q"}], "on": True, "off": []})
    assert out == "1|[p:1][q:2]|Y"


def test_template_unknown_reported_and_blank():
    assert template.render("x{{nope}}y", {}) == "xy"
    assert template.find_unknown("{{a}} {{nope}} {{#each xs}}{{field}}{{/each}}",
                                 {"a": 1, "xs": []}) == ["nope"]


def test_template_dotted():
    assert template.render("{{o.k}}", {"o": {"k": "v"}}) == "v"


# --- github ------------------------------------------------------------------
def test_aggregate_languages_skips_forks():
    langs = github.aggregate_languages(REPOS)
    assert [x["name"] for x in langs] == ["Python", "TypeScript"]
    assert langs[0]["percent"] == 75.0 and langs[0]["color"] == "#3572A5"


def test_summarize_events():
    out = github.summarize_events(EVENTS)
    assert [e["type"] for e in out] == ["PushEvent", "WatchEvent"]
    assert out[0]["line"] == "Pushed 2 commits to [me/app](https://github.com/me/app)"


def test_collect_stats_mocked(monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get())
    data = github.collect_stats("me", token="t0k")
    assert data["stars"] == 15  # fork excluded
    assert data["repos"][0]["name"] == "app"
    assert data["followers"] == 7 and len(data["activity"]) == 2


def test_collect_stats_events_failure_is_warning(monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get(fail_events=True))
    data = github.collect_stats("me")
    assert data["activity"] == [] and "activity unavailable" in data["warnings"][0]


def test_token_sent_as_bearer(monkeypatch):
    seen = {}
    inner = fake_get()

    def spy(url, headers=None, timeout=15.0):
        seen.update(headers or {})
        return inner(url, headers, timeout)

    monkeypatch.setattr(net, "http_get", spy)
    github.fetch_profile("me", "abc")
    assert seen["Authorization"] == "Bearer abc"


# --- rss ---------------------------------------------------------------------
def test_rss_and_atom():
    posts = rss.parse_feed(RSS)
    assert posts[0] == {"title": "First post", "url": "https://blog.example/1",
                        "date": "2026-02-02", "summary": "Hello world"}
    assert rss.parse_feed(ATOM)[0]["url"] == "https://a.example/1"
    assert rss.parse_feed(ATOM)[0]["date"] == "2026-03-04"


def test_rss_invalid():
    with pytest.raises(ValueError):
        rss.parse_feed("<not xml")


def test_net_rejects_non_http():
    # the real implementation, not the test double
    import importlib

    real = importlib.reload(net)
    with pytest.raises(real.NetworkError):
        real.http_get("file:///etc/passwd")


# --- svg ---------------------------------------------------------------------
def test_svg_cards_are_valid_xml_and_escape():
    data = {"name": "A <b> & Co", "username": "a", "public_repos": 3, "stars": 12345,
            "forks": 1, "followers": 2,
            "languages": [{"name": "C++", "percent": 60.0, "color": "#f34b7d"},
                          {"name": "Evil", "percent": 40.0, "color": '"><script>'}]}
    for xml in (svg.stats_card(data), svg.languages_card(data), svg.stats_card(data, "dark")):
        root = ET.fromstring(xml)
        assert root.tag.endswith("svg")
    assert "<script>" not in svg.languages_card(data)
    assert "12.3k" in svg.stats_card(data)
    assert "prefers-color-scheme" in svg.stats_card(data)
    assert "prefers-color-scheme" not in svg.stats_card(data, "light")


def test_languages_card_empty():
    assert "No language data" in svg.languages_card({"languages": []})


# --- render pipeline ---------------------------------------------------------
def test_render_readme_writes_files(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get())
    cfg = make_cfg(tmp_path, feed="https://blog.example/feed.xml")
    (tmp_path / "README.tpl.md").write_text(
        "# {{name}}\n{{stars}} stars\n{{stats_card}}\n{{latest_posts}}\n{{top_repos}}\n")
    out = actions.render_readme(cfg)
    md = (tmp_path / "README.md").read_text()
    assert "# Me Myself" in md and "15 stars" in md
    assert "![GitHub stats](cards/stats.svg)" in md
    assert "[First post](https://blog.example/1) (2026-02-02)" in md
    assert (tmp_path / "cards/stats.svg").is_file() and (tmp_path / "cards/languages.svg").is_file()
    assert (tmp_path / ".livecard/data.json").is_file()
    assert "README.md" in out["changed_files"]
    # second render with identical data: nothing changes
    assert actions.render_readme(cfg)["changed_files"] == []


def test_feed_failure_is_warning_not_error(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get(feed_xml=None))
    cfg = make_cfg(tmp_path, feed="https://blog.example/feed.xml")
    out = actions.render_readme(cfg)
    assert any("feed unavailable" in w for w in out["summary"]["warnings"])


def test_github_failure_raises(tmp_path, monkeypatch):
    def down(url, headers=None, timeout=15.0):
        raise net.NetworkError("HTTP 500")

    monkeypatch.setattr(net, "http_get", down)
    with pytest.raises(R.LivecardError, match="could not fetch"):
        actions.render_readme(make_cfg(tmp_path))
    assert not (tmp_path / "README.md").exists()


def test_offline_requires_cache(tmp_path):
    with pytest.raises(R.LivecardError, match="refresh"):
        actions.render_readme(make_cfg(tmp_path), offline=True)


def test_offline_uses_cache_and_no_network(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "http_get", fake_get())
    cfg = make_cfg(tmp_path)
    actions.refresh_stats(cfg)

    def blocked(*a, **k):
        raise AssertionError("network used in offline mode")

    monkeypatch.setattr(net, "http_get", blocked)
    out = actions.render_readme(cfg, offline=True)
    assert out["summary"]["stars"] == 15


def test_preview_falls_back_to_sample(tmp_path):
    res = actions.preview(make_cfg(tmp_path), template="{{name}} {{stars}}")
    assert res.markdown.startswith("me 342") and res.data["sample"]
    assert not (tmp_path / "README.md").exists()


def test_set_template_and_unknown(tmp_path):
    cfg = make_cfg(tmp_path)
    res = actions.set_template(cfg, text="Hi {{name}} {{bogus}}")
    assert res["unknown_placeholders"] == ["bogus"]
    assert (tmp_path / "README.tpl.md").read_text() == "Hi {{name}} {{bogus}}"
    (tmp_path / "t2.md").write_text("two")
    actions.set_template(cfg, path="t2.md")
    assert (tmp_path / "README.tpl.md").read_text() == "two"


def test_set_template_guards(tmp_path):
    cfg = make_cfg(tmp_path)
    with pytest.raises(R.LivecardError):
        actions.set_template(cfg)
    with pytest.raises(R.LivecardError):
        actions.set_template(cfg, text="a", path="b")
    with pytest.raises(R.LivecardError, match="inside"):
        actions.set_template(cfg, path="/etc/hostname")
    with pytest.raises(R.LivecardError, match="large"):
        actions.set_template(cfg, text="x" * 300_000)


def test_config_roundtrip_and_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECARD_USERNAME", "envuser")
    cfg = load_config(root=tmp_path)
    assert cfg.username == "envuser"
    cfg.feed = "https://x/feed"
    save_config(cfg)
    again = load_config(tmp_path / "livecard.json")
    assert again.feed == "https://x/feed" and again.root == tmp_path.resolve()
    assert json.loads((tmp_path / "livecard.json").read_text())["username"] == "envuser"


def test_init_project_with_workflow(tmp_path):
    created = actions.init_project(make_cfg(tmp_path), workflow=True)
    assert set(created) == {"livecard.json", "README.tpl.md", ".github/workflows/livecard.yml"}
    wf = (tmp_path / ".github/workflows/livecard.yml").read_text()
    assert "cron:" in wf and "livecard render" in wf and "secrets.GITHUB_TOKEN" in wf
    assert actions.init_project(make_cfg(tmp_path)) == []
