"""Theammosource -- STUB scraper (not yet implemented).

Reason: Not yet inspected. TODO: fetch a category page, identify the product card / title / price / link selectors, and implement parse_listings like firearms_outlet_canada.py.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class TheammosourceScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Theammosource scraper not implemented: Not yet inspected. TODO: fetch a category page, identify the product card / title / price / link selectors, and implement parse_listings like firearms_outlet_canada.py.")


SCRAPER = TheammosourceScraper
