"""Generic WooCommerce scraper -- works for ANY WooCommerce store that exposes
the public Store API (most do, it's on by default in modern WooCommerce).

Instead of scraping HTML, this reads the JSON Store API:
    GET {base}/wp-json/wc/store/v1/products?category={id}&per_page=100&page=N
which returns clean, structured product data (name, price, permalink, images,
stock) and is far more robust than CSS selectors.

To add a WooCommerce retailer you don't need a new Python file -- just point a
config block's `module` at "woocommerce" and give it a `base_url`. The scraper
auto-discovers the store's ammunition categories. Optional `options`:

    options:
      category_ids: [123, 456]        # skip discovery, pull these category IDs
      category_match: ["ammo", "9mm"] # extra substrings that mark a category as ammo
      include_all: false              # if true, pull the whole catalogue (heavy)

The harness still does calibre classification from the product title/description
and drops anything that isn't one of the tracked calibres, so pulling a slightly
broad set of "ammunition" categories is fine.
"""
from __future__ import annotations

import html
import json
import logging
import re
from typing import Iterable, List, Optional

from ..config import settings
from . import http
from .base import RawProduct, Scraper

log = logging.getLogger("scraping.woocommerce")

# Category name/slug substrings that indicate an ammunition category.
_AMMO_HINTS = (
    "ammunition", "ammo", "rimfire", "centerfire", "centrefire", "shotshell",
    "shot shell", "cartridge", "rifle ammo", "pistol ammo", "handgun ammo",
    "munition", "calibre",  # French (Canadian bilingual stores, e.g. Quebec)
    "9mm", "223", "5.56", "5,56", "22lr", "22 lr", "12 gauge", "12ga", "12 ga",
    "7.62", "308", "buckshot", "birdshot",
)
# Substrings that mark a category as NOT ammo even if it matched a hint above
# (ammo cans, storage, reloading components, etc.).
_NOT_AMMO = (
    "box", "can ", "cans", "storage", "crate", "primer", "powder", "brass",
    "reload", "press", "die", "tumbler", "accessor", "magazine", "clip",
)

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", s or "")).strip()


def _looks_like_ammo(name: str, slug: str, extra_hints: tuple = ()) -> bool:
    text = f"{name} {slug}".lower()
    if any(bad in text for bad in _NOT_AMMO):
        return False
    return any(hint in text for hint in _AMMO_HINTS + extra_hints)


class WooCommerceScraper(Scraper):
    """Pulls products from a WooCommerce store's public Store API."""

    API = "/wp-json/wc/store/v1"

    def _api(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}{self.API}{path}"

    def _get_json(self, url: str):
        return json.loads(self.fetch(url))

    def _discover_category_ids(self, extra_hints: tuple = ()) -> List[int]:
        """Return WooCommerce category IDs that look like ammunition."""
        ids: List[int] = []
        for page in range(1, 6):  # up to 500 categories
            try:
                cats = self._get_json(
                    self._api(f"/products/categories?per_page=100&page={page}")
                )
            except http.FetchError:
                break
            if not cats:
                break
            for c in cats:
                if c.get("count", 0) and _looks_like_ammo(c.get("name", ""), c.get("slug", ""), extra_hints):
                    ids.append(int(c["id"]))
            if len(cats) < 100:
                break
        return ids

    def _product_to_raw(self, p: dict) -> Optional[RawProduct]:
        name = _strip_html(p.get("name", ""))
        url = p.get("permalink") or ""
        if not name or not url:
            return None

        price: Optional[float] = None
        prices = p.get("prices") or {}
        raw_price = prices.get("price")
        if raw_price not in (None, ""):
            try:
                minor = int(prices.get("currency_minor_unit", 2))
                price = int(raw_price) / (10 ** minor)
            except (ValueError, TypeError):
                price = None

        # A variable product spanning several pack sizes advertises only its
        # cheapest variant's price, which can't be tied to a single round count.
        # Flag it so the harness shows it as "unknown count" instead of ranking
        # a misleading price-per-round.
        rng = prices.get("price_range") or {}
        rankable = not (rng and rng.get("min_amount") != rng.get("max_amount"))

        image_url = None
        imgs = p.get("images") or []
        if imgs:
            image_url = imgs[0].get("src")

        desc = " ".join(filter(None, [
            _strip_html(p.get("short_description", "")),
            _strip_html(p.get("description", "")),
        ]))

        in_stock = p.get("is_in_stock")

        return RawProduct(
            title=name,
            price=price,
            product_url=url,
            image_url=image_url,
            description=desc,
            in_stock=in_stock if isinstance(in_stock, bool) else None,
            rankable=rankable,
        )

    def parse_listings(self) -> Iterable[RawProduct]:
        opts = self.cfg.options
        extra_hints = tuple(str(h).lower() for h in opts.get("category_match", []))

        category_ids = [int(x) for x in opts.get("category_ids", [])]
        if not category_ids and not opts.get("include_all"):
            category_ids = self._discover_category_ids(extra_hints)
            log.info("%s: discovered %d ammo categories", self.key, len(category_ids))

        seen = set()
        max_pages = max(settings.max_pages_per_category, 10)  # JSON is cheap; go deeper

        if opts.get("include_all"):
            # Whole catalogue. Only when explicitly requested -- on a general gun
            # store this pulls firearms/accessories too, which then get
            # mis-tagged by calibre tokens in their names.
            queries = [""]
        elif category_ids:
            queries = [f"&category={cid}" for cid in category_ids]
        else:
            log.warning(
                "%s: no ammunition categories discovered; set options.category_ids "
                "or options.include_all in retailers.yaml to scrape this store",
                self.key,
            )
            queries = []

        for q in queries:
            for page in range(1, max_pages + 1):
                url = self._api(f"/products?per_page=100&page={page}{q}")
                products = self._get_json(url)
                if not products:
                    break
                new_on_page = 0
                for p in products:
                    pid = p.get("id")
                    if pid in seen:
                        continue
                    seen.add(pid)
                    new_on_page += 1
                    raw = self._product_to_raw(p)
                    if raw is not None:
                        yield raw
                if len(products) < 100 or new_on_page == 0:
                    break


SCRAPER = WooCommerceScraper
