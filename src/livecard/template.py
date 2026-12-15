"""A tiny logic-light template engine.

Syntax::

    {{name}}                      variable (dotted paths allowed: {{owner.login}})
    {{#each repos}}...{{/each}}   loop over a list of objects; fields are available inside
    {{#if posts}}...{{/if}}       render the block only when the value is truthy / non-empty

Unknown variables render as an empty string and are reported by `find_unknown`.
`each` and `if` blocks may contain each other but not themselves.
"""

from __future__ import annotations

import re
from typing import Any

EACH = re.compile(r"\{\{#each\s+([\w.]+)\s*\}\}(.*?)\{\{/each\}\}", re.S)
IF = re.compile(r"\{\{#if\s+([\w.]+)\s*\}\}(.*?)\{\{/if\}\}", re.S)
VAR = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
_MISSING = object()


def lookup(ctx: dict[str, Any], dotted: str) -> Any:
    cur: Any = ctx
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


def render(template: str, ctx: dict[str, Any]) -> str:
    """Render `template` with `ctx`."""

    def each(m: re.Match) -> str:
        items = lookup(ctx, m.group(1))
        if not isinstance(items, list):
            return ""
        out = []
        for index, item in enumerate(items, start=1):
            inner = {**ctx, "index": index}
            if isinstance(item, dict):
                inner.update(item)
            else:
                inner["item"] = item
            out.append(render(m.group(2), inner))
        return "".join(out)

    def cond(m: re.Match) -> str:
        value = lookup(ctx, m.group(1))
        return render(m.group(2), ctx) if value is not _MISSING and value else ""

    def var(m: re.Match) -> str:
        value = lookup(ctx, m.group(1))
        if value is _MISSING or value is None:
            return ""
        return str(value)

    text = EACH.sub(each, template)
    text = IF.sub(cond, text)
    return VAR.sub(var, text)


def placeholders(template: str) -> set[str]:
    """All variable / block names referenced by `template`."""
    names = {m.group(1) for m in EACH.finditer(template)}
    names |= {m.group(1) for m in IF.finditer(template)}
    stripped = EACH.sub("", IF.sub("", template))
    names |= {m.group(1) for m in VAR.finditer(stripped)}
    return names


def find_unknown(template: str, ctx: dict[str, Any]) -> list[str]:
    """Top-level placeholders that the context does not define (loop fields are not checked)."""
    outer = EACH.sub(lambda m: "{{#each " + m.group(1) + "}}{{/each}}", template)
    unknown = set()
    for name in placeholders(outer):
        if name in ("index", "item"):
            continue
        if lookup(ctx, name) is _MISSING:
            unknown.add(name)
    return sorted(unknown)
