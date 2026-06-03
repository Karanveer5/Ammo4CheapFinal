"""Common scraper interface + the run harness that turns raw product rows into
normalised, stored listings.

Adding a retailer == subclassing Scraper and implementing parse_listings().
Everything else (calibre classification, round-count parsing, price-per-round,
spec extraction, dedup, storage, status tracking) is handled here.
"""
from __future__ import annotations

import hashlib
import importlib
import logging
from dataclasses import dataclass, field
from typing import Iterable, List, Optional

from .. import db, parsing
from ..config import RetailerConfig
from . import http

log = logging.getLogger("scraping.base")


@dataclass
class RawProduct:
    """What a retailer scraper yields per product. Keep it dumb: just the raw
    fields off the page. Normalisation happens in the harness."""
    title: str
    price: Optional[float]
    product_url: str
    image_url: Optional[str] = None
    description: str = ""
    in_stock: Optional[bool] = None
    # Optional override if the site exposes an explicit round count / caliber.
    round_count: Optional[int] = None
    caliber_key: Optional[str] = None
    # Set False when the advertised price can't be tied to a single round count
    # (e.g. a multi-pack-size "variable" product). The harness then shows the
    # listing under "unknown count" rather than ranking it by price-per-round.
    rankable: bool = True


class Scraper:
    """Base class. Subclasses set `key`/`name` (usually injected from config)
    and implement parse_listings()."""

    def __init__(self, cfg: RetailerConfig) -> None:
        self.cfg = cfg
        self.key = cfg.key
        self.name = cfg.name
        self.base_url = cfg.base_url
        self.categories = cfg.categories

    # ----- to be implemented per retailer ----------------------------------- #
    def parse_listings(self) -> Iterable[RawProduct]:
        """Fetch this retailer's category pages and yield RawProduct items.
        Raise http.BlockedError if the site blocks us; other exceptions are
        caught by the harness and recorded as errors."""
        raise NotImplementedError

    # ----- shared helpers ---------------------------------------------------- #
    def fetch(self, url: str) -> str:
        return http.fetch(url)


def _listing_id(retailer_key: str, product_url: str) -> str:
    return hashlib.sha1(f"{retailer_key}|{product_url}".encode("utf-8")).hexdigest()


def load_scraper(cfg: RetailerConfig) -> Scraper:
    """Import app.scraping.<module> and return its Scraper subclass instance."""
    mod = importlib.import_module(f"app.scraping.{cfg.module}")
    scraper_cls = getattr(mod, "SCRAPER", None)
    if scraper_cls is None:
        # Fall back to the first Scraper subclass defined in the module.
        for obj in vars(mod).values():
            if isinstance(obj, type) and issubclass(obj, Scraper) and obj is not Scraper:
                scraper_cls = obj
                break
    if scraper_cls is None:
        raise ImportError(f"module {cfg.module} defines no Scraper subclass")
    return scraper_cls(cfg)


def run_scraper(cfg: RetailerConfig) -> None:
    """Run one retailer end-to-end: scrape -> normalise -> store -> status.
    Never raises; failures are logged and recorded so the app keeps running."""
    if not cfg.enabled:
        db.update_status(cfg.key, cfg.name, False, "stub",
                         "disabled in config (stub / unsupported)", 0)
        return

    try:
        scraper = load_scraper(cfg)
    except Exception as exc:  # noqa: BLE001
        log.exception("could not load scraper %s", cfg.key)
        db.update_status(cfg.key, cfg.name, True, "error", f"load failed: {exc}", 0)
        return

    # On failure we keep whatever listings we already have for this retailer and
    # report that count, so a transient block/error doesn't make the UI claim 0.
    kept = db.count_for_retailer(cfg.key)
    try:
        raw_products = list(scraper.parse_listings())
    except http.BlockedError as exc:
        log.warning("%s blocked: %s", cfg.key, exc)
        db.update_status(cfg.key, cfg.name, True, "blocked", str(exc), kept)
        return
    except NotImplementedError:
        db.update_status(cfg.key, cfg.name, True, "stub", "not implemented yet", kept)
        return
    except http.FetchError as exc:
        # Site unreachable (network/DNS/timeout) after retries -- expected, not a
        # bug. Log one clean line instead of a full traceback.
        log.warning("%s unreachable: %s", cfg.key, exc)
        db.update_status(cfg.key, cfg.name, True, "error", "unreachable (network/DNS)", kept)
        return
    except Exception as exc:  # noqa: BLE001
        log.exception("%s scrape error", cfg.key)
        db.update_status(cfg.key, cfg.name, True, "error", str(exc), kept)
        return

    rows = []
    seen_ids = set()
    for p in raw_products:
        if not p.title or not p.product_url:
            continue
        caliber = p.caliber_key or parsing.classify_caliber(p.title) or parsing.classify_caliber(p.description)
        if caliber not in parsing.CALIBER_KEYS:
            continue  # not one of the tracked calibres -> skip
        rounds = p.round_count if p.round_count else parsing.parse_round_count(p.title, p.description)
        ppr = parsing.compute_price_per_round(p.price, rounds)
        if not p.rankable or (ppr is not None and ppr < parsing.MIN_PLAUSIBLE_PPR):
            # Either the scraper flagged the price as not tied to a single round
            # count (multi-pack variable product), or the computed value is
            # implausibly low (same root cause). Drop to "unknown count" so it
            # can't sit at the top of the cheapest-first ranking.
            rounds, ppr = None, None
        specs = parsing.parse_specs(p.title, p.description)
        lid = _listing_id(cfg.key, p.product_url)
        if lid in seen_ids:
            continue
        seen_ids.add(lid)
        rows.append({
            "id": lid,
            "retailer_key": cfg.key,
            "retailer_name": cfg.name,
            "caliber_key": caliber,
            "title": p.title.strip(),
            "price": p.price,
            "currency": "CAD",
            "round_count": rounds,
            "price_per_round": ppr,
            "brand": specs["brand"],
            "grain": specs["grain"],
            "bullet_type": specs["bullet_type"],
            "casing": specs["casing"],
            "product_url": p.product_url,
            "image_url": p.image_url,
            "in_stock": None if p.in_stock is None else (1 if p.in_stock else 0),
        })

    written = db.upsert_listings(rows)
    db.delete_stale(cfg.key, list(seen_ids))
    msg = f"{written} tracked listings from {len(raw_products)} products scraped"
    db.update_status(cfg.key, cfg.name, True, "ok", msg, written)
    log.info("%s: %s", cfg.key, msg)
