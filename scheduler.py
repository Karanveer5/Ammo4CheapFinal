"""Scraper scheduling. Two modes:

  * CONTINUOUS (settings.scheduler.continuous: true) -- a single background
    worker walks the retailer list one site at a time, forever, with a short gap
    between sites. This keeps prices and newly-reachable sites "always updating"
    without hammering anything: only one site is hit at a time and each domain
    still obeys the per-domain throttle in http.py.

  * INTERVAL (continuous: false) -- the classic mode: one recurring APScheduler
    job per retailer on a fixed clock, plus an optional immediate startup pass.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from .config import load_retailers, settings
from .scraping.base import run_scraper

log = logging.getLogger("scheduler")

_scheduler: BackgroundScheduler = None  # type: ignore
_continuous_stop: threading.Event = threading.Event()
_continuous_thread: threading.Thread = None  # type: ignore


def _run_one(retailer_key: str) -> None:
    # Reload config each run so edits to retailers.yaml take effect without code
    # changes (and so a job always has a fresh RetailerConfig).
    for cfg in load_retailers():
        if cfg.key == retailer_key:
            run_scraper(cfg)
            return


def scrape_all_now() -> None:
    """Run every retailer once, sequentially (used on startup and by /api/refresh)."""
    for cfg in load_retailers():
        try:
            run_scraper(cfg)
        except Exception:  # noqa: BLE001  -- run_scraper shouldn't raise, but be safe
            log.exception("unexpected error running %s", cfg.key)


def _continuous_loop() -> None:
    """Walk the retailer list one site at a time, forever. Reloads config each
    lap so edits to retailers.yaml (new sites, enable/disable) take effect on the
    next pass without a restart. Sleeps `continuous_gap_seconds` between sites."""
    gap = settings.continuous_gap_seconds
    lap = 0
    while not _continuous_stop.is_set():
        lap += 1
        retailers = load_retailers()
        log.info("continuous lap %d: %d retailers", lap, len(retailers))
        for cfg in retailers:
            if _continuous_stop.is_set():
                return
            try:
                run_scraper(cfg)
            except Exception:  # noqa: BLE001 -- run_scraper shouldn't raise, but be safe
                log.exception("unexpected error running %s", cfg.key)
            # Interruptible sleep so shutdown is prompt.
            if _continuous_stop.wait(gap):
                return


def start() -> BackgroundScheduler:
    global _scheduler, _continuous_thread

    if settings.continuous:
        _continuous_stop.clear()
        _continuous_thread = threading.Thread(
            target=_continuous_loop, name="continuous-scrape", daemon=True
        )
        _continuous_thread.start()
        log.info(
            "scheduler started in CONTINUOUS mode: rolling one site at a time, "
            "%ss gap between sites", settings.continuous_gap_seconds,
        )
        return _scheduler  # type: ignore[return-value]

    _scheduler = BackgroundScheduler(timezone="UTC")
    retailers = load_retailers()
    interval = timedelta(minutes=settings.interval_minutes)

    for i, cfg in enumerate(retailers):
        # Even disabled retailers get a job so their "stub" status refreshes;
        # run_scraper short-circuits disabled ones cheaply.
        first = datetime.utcnow() + timedelta(seconds=settings.startup_stagger_seconds * (i + 1))
        _scheduler.add_job(
            _run_one,
            "interval",
            args=[cfg.key],
            minutes=settings.interval_minutes,
            next_run_time=first,
            id=f"scrape_{cfg.key}",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

    _scheduler.start()
    log.info("scheduler started: %d retailers, every %s min", len(retailers), settings.interval_minutes)

    if settings.run_on_startup:
        # Kick an immediate full pass on a background thread so server startup
        # isn't blocked by network I/O.
        threading.Thread(target=scrape_all_now, name="startup-scrape", daemon=True).start()

    return _scheduler


def shutdown() -> None:
    _continuous_stop.set()
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
