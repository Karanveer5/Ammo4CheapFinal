"""Tenda -- STUB scraper (not yet implemented).

Reason: Behind a Sucuri WAF JavaScript challenge that blocks non-browser clients. Needs Playwright + challenge solving.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class TendaScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Tenda scraper not implemented: Behind a Sucuri WAF JavaScript challenge that blocks non-browser clients. Needs Playwright + challenge solving.")


SCRAPER = TendaScraper
