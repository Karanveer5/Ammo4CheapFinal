"""Auto-detecting scraper -- point it at ANY store URL and it figures out the
platform at runtime, then delegates to the matching generic scraper.

This is what lets the retailer list grow without writing code: add a config
block with `module: auto` and a `base_url`, and on each run it probes the site:

    1. Shopify?     GET {base}/products.json            -> ShopifyScraper
    2. WooCommerce? GET {base}/wp-json/wc/store/v1/...   -> WooCommerceScraper

If neither responds, it raises so the harness records a clean "error" status
(the site needs a bespoke module or is JS-only / bot-walled) and the rest of the
app keeps running.
"""
from __future__ import annotations

import json
import logging
from typing import Iterable

from . import http
from .base import RawProduct, Scraper
from .shopify import ShopifyScraper
from .woocommerce import WooCommerceScraper

log = logging.getLogger("scraping.auto")


class AutoScraper(Scraper):
    def _detect(self) -> str:
        base = self.base_url.rstrip("/")

        # Shopify: /products.json returns {"products": [...]}
        try:
            data = json.loads(http.fetch(f"{base}/products.json?limit=1"))
            if isinstance(data, dict) and "products" in data:
                return "shopify"
        except (http.FetchError, http.BlockedError, ValueError):
            pass

        # WooCommerce: Store API returns a JSON array
        try:
            data = json.loads(http.fetch(f"{base}/wp-json/wc/store/v1/products?per_page=1"))
            if isinstance(data, list):
                return "woocommerce"
        except (http.FetchError, http.BlockedError, ValueError):
            pass

        return "unknown"

    def parse_listings(self) -> Iterable[RawProduct]:
        platform = self._detect()
        log.info("%s: detected platform=%s", self.key, platform)
        if platform == "shopify":
            yield from ShopifyScraper(self.cfg).parse_listings()
        elif platform == "woocommerce":
            yield from WooCommerceScraper(self.cfg).parse_listings()
        else:
            raise http.FetchError(
                "no supported platform detected (not Shopify or WooCommerce Store API); "
                "needs a bespoke scraper or is JS-only / bot-protected"
            )


SCRAPER = AutoScraper
