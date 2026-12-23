"""Stop Render's free tier from putting the app to sleep.

Render does that after 15 minutes without a request from outside, and the next
visitor then waits for it to start again. So the app visits its own public
address more often than that.
"""

from __future__ import annotations

import logging
import threading
import time

import requests

from . import config

log = logging.getLogger("freeroom.keepawake")


def ping(url: str) -> None:
    try:
        requests.get(url, timeout=30).raise_for_status()
    except requests.RequestException as exc:     # the next round tries again
        log.warning("Keep-awake ping failed: %s", exc)


def start(public_url: str = config.PUBLIC_URL,
          seconds: int = config.KEEP_AWAKE_SECONDS) -> threading.Thread | None:
    """Ping in the background. Does nothing without a public address (your laptop, tests)."""
    if not public_url or seconds <= 0:
        return None

    def run() -> None:
        while True:
            time.sleep(seconds)
            ping(public_url.rstrip("/") + "/healthz")

    thread = threading.Thread(target=run, name="keepawake", daemon=True)
    thread.start()
    return thread
