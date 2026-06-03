"""Bass Pro Canada -- STUB scraper (not yet implemented).

Reason: Returns HTTP 403 to non-browser clients. Needs browser-grade headers/Playwright.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class BassProCanadaScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Bass Pro Canada scraper not implemented: Returns HTTP 403 to non-browser clients. Needs browser-grade headers/Playwright.")


SCRAPER = BassProCanadaScraper
