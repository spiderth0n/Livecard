"""SVG card generators. Cards adapt to light/dark via prefers-color-scheme."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

THEMES = {
    "light": {"bg": "#ffffff", "border": "#d0d7de", "title": "#0969da", "text": "#1f2328",
              "muted": "#656d76"},
    "dark": {"bg": "#0d1117", "border": "#30363d", "title": "#58a6ff", "text": "#e6edf3",
             "muted": "#8b949e"},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def _style(theme: str) -> str:
    light, dark = THEMES["light"], THEMES["dark"]
    fixed = THEMES.get(theme)

    def rules(t: dict) -> str:
        return (f".bg{{fill:{t['bg']};stroke:{t['border']}}}.title{{fill:{t['title']}}}"
                f".text{{fill:{t['text']}}}.muted{{fill:{t['muted']}}}")

    base = f"text{{font-family:{FONT}}}.title{{font-size:18px;font-weight:600}}"
    if fixed:
        return base + rules(fixed)
    return base + rules(light) + "@media (prefers-color-scheme: dark){" + rules(dark) + "}"


def _color(value: str) -> str:
    """Only allow hex colours so cached data cannot inject markup."""
    ok = isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}", value)
    return value if ok else "#8b949e"


def _fmt(n: int) -> str:
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1000:.1f}k"
    return f"{n:,}"


def stats_card(data: dict, theme: str = "auto") -> str:
    """495x195 stats card: repos, stars, forks, followers."""
    title = escape(f"{data.get('name') or data.get('username', '')}'s GitHub stats")
    rows = [
        ("Public repos", data.get("public_repos", 0)),
        ("Total stars", data.get("stars", 0)),
        ("Total forks", data.get("forks", 0)),
        ("Followers", data.get("followers", 0)),
    ]
    body = []
    for i, (label, value) in enumerate(rows):
        y = 78 + i * 28
        body.append(f'<text class="muted" x="25" y="{y}" font-size="14">{escape(label)}</text>')
        body.append(
            f'<text class="text" x="470" y="{y}" font-size="14" font-weight="600" '
            f'text-anchor="end">{_fmt(value)}</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195" '
        f'role="img" aria-label="{title}"><title>{title}</title><style>{_style(theme)}</style>'
        '<rect class="bg" x="0.5" y="0.5" rx="6" width="494" height="194"/>'
        f'<text class="title" x="25" y="38">{title}</text>' + "".join(body) + "</svg>"
    )


def languages_card(data: dict, theme: str = "auto") -> str:
    """300px wide card: stacked language bar and legend."""
    langs = data.get("languages") or []
    width, bar_w = 300, 250
    segs, legend = [], []
    x = 25.0
    for lang in langs:
        w = max(bar_w * float(lang["percent"]) / 100, 1.0)
        col = _color(lang["color"])
        segs.append(f'<rect x="{x:.1f}" y="55" width="{w:.1f}" height="8" fill="{col}"/>')
        x += w
    for i, lang in enumerate(langs):
        c, row = i % 2, i // 2
        lx, ly = 25 + c * 130, 90 + row * 24
        legend.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{_color(lang["color"])}"/>'
            f'<text class="text" x="{lx + 16}" y="{ly}" font-size="12">{escape(lang["name"])} '
            f'<tspan class="muted">{lang["percent"]}%</tspan></text>'
        )
    if not langs:
        legend.append('<text class="muted" x="25" y="95" font-size="13">No language data</text>')
    height = max(195, 90 + ((len(langs) + 1) // 2) * 24 + 15)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Top languages">'
        f'<title>Top languages</title><style>{_style(theme)}</style>'
        f'<rect class="bg" x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}"/>'
        '<text class="title" x="25" y="35">Top languages</text>'
        + "".join(segs) + "".join(legend) + "</svg>"
    )
