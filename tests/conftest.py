"""Every test runs with the network blocked; tests install their own fake `http_get`."""

import pytest

from livecard import net


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(url, headers=None, timeout=15.0):
        raise AssertionError(f"unexpected network call: {url}")

    monkeypatch.setattr(net, "http_get", blocked)


EVENTS = [
    {"type": "PushEvent", "repo": {"name": "me/app"}, "created_at": "2026-02-01T10:00:00Z",
     "payload": {"size": 2}},
    {"type": "WatchEvent", "repo": {"name": "x/y"}, "created_at": "2026-02-01T09:00:00Z",
     "payload": {}},
    {"type": "GistEvent", "repo": {"name": "ignored/one"}, "created_at": "2026-01-01T00:00:00Z"},
]
PROFILE = {"login": "me", "name": "Me Myself", "bio": "Hacker", "followers": 7, "following": 3,
           "public_repos": 3, "html_url": "https://github.com/me", "avatar_url": ""}
REPOS = [
    {"name": "app", "html_url": "https://github.com/me/app", "description": "The app",
     "stargazers_count": 10, "forks_count": 2, "language": "Python", "size": 300, "fork": False},
    {"name": "web", "html_url": "https://github.com/me/web", "description": None,
     "stargazers_count": 5, "forks_count": 1, "language": "TypeScript", "size": 100, "fork": False},
    {"name": "forked", "html_url": "https://github.com/me/forked", "description": "",
     "stargazers_count": 999, "forks_count": 0, "language": "Go", "size": 5000, "fork": True},
]
RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>First post</title><link>https://blog.example/1</link>
<pubDate>Mon, 02 Feb 2026 10:00:00 GMT</pubDate>
<description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description></item>
<item><title>Second</title><link>https://blog.example/2</link></item>
</channel></rss>"""
ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom one</title><link rel="alternate" href="https://a.example/1"/>
<updated>2026-03-04T00:00:00Z</updated><summary>Sum</summary></entry></feed>"""


def fake_get(feed_xml: str | None = RSS, fail_events: bool = False):
    """Return a fake `http_get` serving GitHub API fixtures and an RSS feed."""
    import json

    from livecard import net

    calls: list[str] = []

    def get(url, headers=None, timeout=15.0):
        calls.append(url)
        if url.endswith("/users/me"):
            return json.dumps(PROFILE).encode()
        if "/users/me/repos" in url:
            return json.dumps(REPOS).encode()
        if "/events/public" in url:
            if fail_events:
                raise net.NetworkError("HTTP 403")
            return json.dumps(EVENTS).encode()
        if url == "https://blog.example/feed.xml" and feed_xml is not None:
            return feed_xml.encode()
        raise net.NetworkError(f"HTTP 404 for {url}")

    get.calls = calls  # type: ignore[attr-defined]
    return get
