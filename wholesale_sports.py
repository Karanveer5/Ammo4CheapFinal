"""Wholesale Sports -- STUB scraper (not yet implemented).

Reason: Retailer is defunct / domain inactive. Likely permanently unavailable.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class WholesaleSportsScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Wholesale Sports scraper not implemented: Retailer is defunct / domain inactive. Likely permanently unavailable.")


SCRAPER = WholesaleSportsScraper
