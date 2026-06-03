"""Al Flaherty's -- STUB scraper (not yet implemented).

Reason: BigCommerce store whose category pages load products via an async JS widget; products are not in the raw HTML. Use Playwright to render, then reuse BigCommerce selectors (li.product / h2.card-title a / span.price--withoutTax).

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class AlFlahertysScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Al Flaherty's scraper not implemented: BigCommerce store whose category pages load products via an async JS widget; products are not in the raw HTML. Use Playwright to render, then reuse BigCommerce selectors (li.product / h2.card-title a / span.price--withoutTax).")


SCRAPER = AlFlahertysScraper
