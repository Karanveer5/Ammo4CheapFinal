"""Polite HTTP client shared by all scrapers.

Provides:
  * a requests.Session with a real User-Agent
  * robots.txt checking (cached per host)
  * per-domain throttling (min delay between requests to the same host)
  * retry with exponential backoff
  * a typed exception (BlockedError) so the scheduler can flag blocked sites
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Dict, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

from ..config import settings

log = logging.getLogger("scraping.http")


class BlockedError(Exception):
    """Raised when a site blocks us (403/429/robots disallow/anti-bot)."""


class FetchError(Exception):
    """Raised when a request fails after all retries (non-blocking)."""


_session: Optional[requests.Session] = None
_robots_cache: Dict[str, Optional[RobotFileParser]] = {}
_last_request_at: Dict[str, float] = {}
_lock = threading.Lock()


def get_session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update({
            "User-Agent": settings.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-CA,en;q=0.9",
        })
        _session = s
    return _session


def _host(url: str) -> str:
    return urlparse(url).netloc.lower()


def _robots_for(url: str) -> Optional[RobotFileParser]:
    host = _host(url)
    if host in _robots_cache:
        return _robots_cache[host]
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = get_session().get(robots_url, timeout=settings.timeout_seconds)
        if resp.status_code >= 400:
            rp = None  # no robots => allowed
        else:
            rp.parse(resp.text.splitlines())
    except requests.RequestException:
        rp = None
    _robots_cache[host] = rp
    return rp


def allowed_by_robots(url: str) -> bool:
    if not settings.respect_robots:
        return True
    rp = _robots_for(url)
    if rp is None:
        return True
    return rp.can_fetch(settings.user_agent, url)


def _throttle(host: str) -> None:
    """Block until at least min_delay_seconds has elapsed since the last request
    to this host."""
    with _lock:
        last = _last_request_at.get(host, 0.0)
        wait = settings.min_delay_seconds - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        _last_request_at[host] = time.monotonic()


def fetch(url: str) -> str:
    """GET a URL politely. Raises BlockedError if blocked, FetchError on other
    persistent failures. Returns response text on success."""
    if not allowed_by_robots(url):
        raise BlockedError(f"robots.txt disallows {url}")

    host = _host(url)
    last_exc: Optional[Exception] = None
    for attempt in range(settings.max_retries):
        _throttle(host)
        try:
            resp = get_session().get(url, timeout=settings.timeout_seconds)
        except requests.RequestException as exc:
            last_exc = exc
            log.warning("fetch error (%s) attempt %d/%d: %s", url, attempt + 1, settings.max_retries, exc)
        else:
            if resp.status_code in (403, 429) or resp.status_code == 503:
                # Treat as a (possibly temporary) block.
                raise BlockedError(f"HTTP {resp.status_code} from {url}")
            if 500 <= resp.status_code < 600:
                last_exc = FetchError(f"HTTP {resp.status_code}")
                log.warning("server error %s for %s", resp.status_code, url)
            elif resp.status_code >= 400:
                raise FetchError(f"HTTP {resp.status_code} from {url}")
            else:
                return resp.text
        # backoff before next attempt
        if attempt < settings.max_retries - 1:
            time.sleep(settings.backoff_base_seconds * (2 ** attempt))

    raise FetchError(f"failed after {settings.max_retries} attempts: {last_exc}")
