"""
The only module that talks to the network.

Keeping requests here gives one place for timeouts and headers, and lets the
tests replace the network with fake responses.
"""

import json
import urllib.request

TIMEOUT_SECONDS = 30
USER_AGENT = "Mozilla/5.0 (compatible; blog-watcher/2.0)"


def get_text(url: str) -> str:
    """Download a URL and return its body as text.

    Raises OSError on failure.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def post_json(url: str, payload: dict) -> None:
    """POST a dictionary as JSON. Raises OSError on failure."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS):
        pass
