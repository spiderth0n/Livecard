"""Minimal RSS 2.0 / Atom parser (stdlib only)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from . import net

ATOM = "{http://www.w3.org/2005/Atom}"
_TAGS = re.compile(r"<[^>]+>")


def _clean(text: str | None, limit: int = 160) -> str:
    plain = re.sub(r"\s+", " ", _TAGS.sub("", text or "")).strip()
    return plain if len(plain) <= limit else plain[: limit - 1].rstrip() + "…"


def _date(raw: str | None) -> str:
    if not raw:
        return ""
    raw = raw.strip()
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except (TypeError, ValueError):
        return raw[:10]


def parse_feed(xml_text: str | bytes, limit: int = 5) -> list[dict]:
    """Parse RSS or Atom into `[{title, url, date, summary}]`."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid feed XML: {exc}") from exc
    posts: list[dict] = []
    for item in root.iter("item"):
        posts.append(
            {
                "title": _clean(item.findtext("title"), 200),
                "url": (item.findtext("link") or "").strip(),
                "date": _date(item.findtext("pubDate")),
                "summary": _clean(item.findtext("description")),
            }
        )
    for entry in root.iter(ATOM + "entry"):
        link = ""
        for ln in entry.findall(ATOM + "link"):
            if ln.get("rel", "alternate") == "alternate":
                link = ln.get("href", "")
                break
        when = entry.findtext(ATOM + "updated") or entry.findtext(ATOM + "published") or ""
        summary = entry.findtext(ATOM + "summary") or entry.findtext(ATOM + "content")
        posts.append(
            {
                "title": _clean(entry.findtext(ATOM + "title"), 200),
                "url": link,
                "date": when[:10],
                "summary": _clean(summary),
            }
        )
    return [p for p in posts if p["title"] and p["url"]][:limit]


def fetch_posts(url: str, limit: int = 5) -> list[dict]:
    return parse_feed(net.http_get(url), limit)
