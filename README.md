# Livecard

**A self-updating GitHub profile README.** Write a template once; Livecard fills it with live data
(repos, stars, languages, recent activity, latest blog posts), draws SVG stat cards, and a daily
GitHub Actions workflow commits the refreshed result. Edit the template from a responsive
installable PWA on desktop or phone, or let an AI client drive it through MCP tools.

- Python 3.11+, **zero runtime dependencies** (stdlib only)
- GitHub stats from the public API (optional `GITHUB_TOKEN` for higher rate limits)
- Optional RSS / Atom feed for "latest posts"
- SVG cards (stats + top languages) with automatic light/dark mode
- Daily scheduled workflow, CLI, MCP server, PWA preview/editor
- Tests mock every network call and pass offline

## Quick start

```bash
git clone https://github.com/spiderth0n/Livecard && cd Livecard
make install                      # venv + editable install with dev extras
make test                         # pytest (offline) + ruff
make demo                         # render the example profile offline into demo-out/

# in your own folder:
livecard -u <your-username> init  # writes livecard.json and README.tpl.md
livecard render                   # fetch live data, write README.md and cards/*.svg
livecard preview                  # PWA editor at http://127.0.0.1:8765
```

### CLI

| Command | What it does |
| --- | --- |
| `livecard init [--workflow] [--force]` | Create `livecard.json`, `README.tpl.md` (and the workflow) |
| `livecard render [--offline] [--dry-run] [--check] [--feed URL]` | Fetch data, render README + cards. `--check` exits 1 if files are stale |
| `livecard preview [--host H] [--port P] [--open]` | Serve the PWA preview/editor |
| `livecard set-template (--file F | --text T)` | Replace the template |
| `livecard refresh` | Fetch stats into `.livecard/data.json` only |
| `livecard mcp` | MCP server on stdio |

Global flags: `-u/--username`, `-c/--config`. The username falls back to `LIVECARD_USERNAME`,
`GITHUB_REPOSITORY_OWNER`, then `GITHUB_ACTOR`.

### livecard.json

```json
{ "username": "octocat", "template": "README.tpl.md", "output": "README.md",
  "cards_dir": "cards", "feed": "https://example.com/feed.xml",
  "max_repos": 5, "max_activity": 5, "max_posts": 5, "theme": "auto" }
```

## Template syntax

`README.tpl.md` is Markdown/HTML with placeholders:

| Placeholder | Value |
| --- | --- |
| `{{name}}` `{{username}}` `{{bio}}` | Profile fields |
| `{{public_repos}}` `{{stars}}` `{{forks}}` `{{followers}}` `{{following}}` | Counts (stars/forks exclude forks) |
| `{{stats_card}}` `{{languages_card}}` | Markdown images of the generated SVG cards |
| `{{cards_path}}` | Cards directory, for hand-written `<img>` tags |
| `{{languages_inline}}` `{{top_languages}}` | Languages as text / bullet list |
| `{{top_repos}}` `{{recent_activity}}` `{{latest_posts}}` | Ready-made bullet lists |
| `{{updated_at}}` | UTC date of the data (so the file changes at most once a day) |
| `{{#each repos}}…{{/each}}` | Loop; also `languages`, `activity`, `posts`. Fields inside: `name url description stars forks language` (repos), `name percent color` (languages), `line text repo url date` (activity), `title url date summary` (posts), plus `{{index}}` |
| `{{#if posts}}…{{/if}}` | Render only when non-empty / truthy |

Unknown placeholders render empty and are reported as a warning.

## Keep your profile fresh: GitHub Actions

GitHub only shows a profile README from a repository **named exactly like your username**
(for example `spiderth0n/spiderth0n`). Livecard never creates or touches that repo for you. To use it:

1. Create the repo `<username>/<username>` (public) if you do not have it.
2. In it, run `livecard init --workflow` locally, or copy by hand:
   - `src/livecard/data/profile-workflow.yml` from this repo to `.github/workflows/livecard.yml`
   - your `README.tpl.md` and `livecard.json` to the repo root
3. Commit and push. In the repo, **Settings → Actions → General → Workflow permissions** must allow
   **Read and write**; the workflow also declares `permissions: contents: write`.
4. Run it once from the **Actions** tab (**Run workflow**) or wait for the daily 03:17 UTC schedule.

The workflow installs Livecard from this repo, runs `livecard render` with the built-in
`GITHUB_TOKEN`, and commits `README.md` and `cards/` only when something changed.
Scheduled workflows are paused by GitHub after 60 days without repository activity; re-enable
them from the Actions tab if that happens.

## PWA preview / editor (desktop and mobile)

`livecard preview` serves a mobile-first, installable web app: a template editor and a live
rendered preview. Below 900 px (phones) it shows **Edit / Preview** tabs; on desktop the two sit
side by side. It has a web manifest, a service worker (offline app shell, last render cached), a
Save button (writes `README.tpl.md`) and **Refresh stats** (live fetch).

- **Desktop:** open the URL, then use the browser's *Install app* option.
- **Phone, same Wi-Fi:** `livecard preview --host 0.0.0.0` and open `http://<computer-ip>:8765`. Browsers
  only offer installation over HTTPS or localhost, so for a true install use a tunnel/HTTPS proxy.
  The editor has no login, so only expose it on networks you trust.
- The API rejects cross-origin writes and non-JSON bodies.

## MCP server

`livecard mcp` (or `livecard-mcp`) speaks newline-delimited JSON-RPC 2.0 on stdio:
`initialize`, `tools/list`, `tools/call`. The project directory is `LIVECARD_HOME` (default: cwd).

| Tool | Arguments | Effect |
| --- | --- | --- |
| `render_readme` | `username?` `offline?` `write?` | Fetch live data, render README + cards, write them |
| `preview` | `template?` `include_cards?` | Render without writing; sample data if nothing cached |
| `set_template` | `template?` `path?` | Replace the template; reports unknown placeholders |
| `refresh_stats` | `username?` | Fetch stats and posts into the cache |

Claude Desktop config:

```json
{ "mcpServers": { "livecard": { "command": "livecard", "args": ["mcp"],
  "env": { "LIVECARD_HOME": "/path/to/profile-repo" } } } }
```

## Architecture

```
 livecard.json + README.tpl.md
        │
        ▼
  ┌───────────┐  GitHub API / RSS   ┌──────────┐   ┌────────────┐
  │ render.py │ ◄─── github.py ─────┤  net.py  │   │ cache      │
  │  context  │ ◄─── rss.py ────────┤ (only    │   │ .livecard/ │
  └─────┬─────┘                     │ network) │   └────────────┘
        │ template.py + svg.py      └──────────┘
        ▼
  README.md + cards/*.svg
        ▲
  actions.py  ◄── cli.py · mcp_server.py · preview.py (+ web/ PWA)
```

`net.http_get` is the single network entry point, which is why tests can mock everything.

## Replin: package as a desktop or mobile plugin

[Replin](https://github.com/spiderth0n/Replin) converts MCP servers into plugins for Claude Desktop,
generic MCP clients, Android and iOS. A ready manifest is in
[`replin/livecard-manifest.json`](replin/livecard-manifest.json).

```bash
pip install -e .                                   # Livecard must be installed where the plugin runs
replin convert replin/livecard-manifest.json claude_desktop --out dist
replin convert replin/livecard-manifest.json generic_mcp    --out dist
replin convert replin/livecard-manifest.json android_shell  --out dist
replin convert replin/livecard-manifest.json ios_shell      --out dist
# Bundle the Python project into the Android/iOS payload:
replin convert replin/livecard-manifest.json android_shell --bundle python --project . --out dist
# Or let Replin probe the live server instead of using the manifest:
replin convert "livecard mcp" claude_desktop --out dist
```

The Android/iOS outputs are host-app integration code (service / extension stubs), not finished
apps. See the Replin README for what a host app must add.

## Development

```bash
make install && make test       # 30+ offline tests, ruff clean
python scripts/make_icons.py    # regenerate PWA PNG icons (stdlib only)
```

CI (`.github/workflows/ci.yml`) runs ruff and pytest on Python 3.11 to 3.13.

## License and EULA

- [`LICENSE`](LICENSE): **MIT**, covering the source code.
- [`EULA.md`](EULA.md): terms for **end users of packaged or hosted builds** (for example plugins
  produced by Replin). It is a template, not legal advice. The MIT License governs the source.
