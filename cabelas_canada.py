"""Cabela's Canada -- STUB scraper (not yet implemented).

Reason: JS-rendered catalogue with aggressive bot protection. Needs Playwright.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class CabelasCanadaScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Cabela's Canada scraper not implemented: JS-rendered catalogue with aggressive bot protection. Needs Playwright.")


SCRAPER = CabelasCanadaScraper
