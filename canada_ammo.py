"""Canada Ammo -- STUB scraper (not yet implemented).

Reason: Domain appears parked/for-sale (redirects to HugeDomains). No live store to scrape.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class CanadaAmmoScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Canada Ammo scraper not implemented: Domain appears parked/for-sale (redirects to HugeDomains). No live store to scrape.")


SCRAPER = CanadaAmmoScraper
