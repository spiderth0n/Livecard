"""The only module that touches the network. Tests replace `http_get`."""

from __future__ import annotations

import urllib.error
import urllib.request

USER_AGENT = "livecard/0.1 (+https://github.com/spiderth0n/Livecard)"


class NetworkError(RuntimeError):
    """Raised when an HTTP request fails."""


def http_get(url: str, headers: dict[str, str] | None = None, timeout: float = 15.0) -> bytes:
    """GET `url` and return the body bytes. Only http(s) URLs are allowed."""
    if not url.lower().startswith(("https://", "http://")):
        raise NetworkError(f"unsupported URL scheme: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise NetworkError(f"HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(f"request failed for {url}: {exc}") from exc
