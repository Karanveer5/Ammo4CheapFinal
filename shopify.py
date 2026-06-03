"""Generic Shopify scraper -- works for ANY Shopify store via its public
`/products.json` endpoint (exposed by default on Shopify).

Returns structured JSON (title, variants[].price, images, body_html), so no CSS
selectors. Like the WooCommerce scraper, adding a Shopify retailer is just a
config block with `module: shopify` and a `base_url` -- no new Python.

`/products.json` has no server-side category filter, so we pull pages of the
catalogue and let the harness classify calibre from the title/description and
drop anything that isn't a tracked calibre.
"""
from __future__ import annotations

import html
import json
import logging
import re
from typing import Iterable, Optional

from ..config import settings
from .base import RawProduct, Scraper

log = logging.getLogger("scraping.shopify")

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", s or "")).strip()


class ShopifyScraper(Scraper):
    def _product_to_raw(self, p: dict) -> Optional[RawProduct]:
        title = _strip_html(p.get("title", ""))
        handle = p.get("handle")
        if not title or not handle:
            return None
        url = f"{self.base_url.rstrip('/')}/products/{handle}"

        variants = p.get("variants") or []
        prices = []
        any_available = False
        for v in variants:
            try:
                prices.append(float(v.get("price")))
            except (TypeError, ValueError):
                pass
            if v.get("available"):
                any_available = True
        price = min(prices) if prices else None

        # Multiple variants at different prices => the listed price (the cheapest
        # variant) can't be tied to one round count; don't rank it.
        rankable = len(set(prices)) <= 1

        image_url = None
        imgs = p.get("images") or []
        if imgs:
            image_url = imgs[0].get("src")

        desc = " ".join(filter(None, [
            p.get("product_type", ""),
            _strip_html(p.get("body_html", "")),
            " ".join(p.get("tags", []) if isinstance(p.get("tags"), list) else []),
        ]))

        in_stock = any_available if variants else None

        return RawProduct(
            title=title,
            price=price,
            product_url=url,
            image_url=image_url,
            description=desc,
            in_stock=in_stock,
            rankable=rankable,
        )

    def parse_listings(self) -> Iterable[RawProduct]:
        max_pages = max(settings.max_pages_per_category, 10)
        for page in range(1, max_pages + 1):
            url = f"{self.base_url.rstrip('/')}/products.json?limit=250&page={page}"
            data = json.loads(self.fetch(url))
            products = data.get("products") if isinstance(data, dict) else None
            if not products:
                break
            for p in products:
                raw = self._product_to_raw(p)
                if raw is not None:
                    yield raw
            if len(products) < 250:
                break


SCRAPER = ShopifyScraper
