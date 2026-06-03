"""Wanstalls -- STUB scraper (not yet implemented).

Reason: DNS did not resolve during development. Confirm the current domain, then implement.

To implement: copy the structure of firearms_outlet_canada.py, set the right
CSS selectors (or JSON endpoint), and flip enabled: true in config/retailers.yaml.
"""
from __future__ import annotations

from typing import Iterable

from .base import RawProduct, Scraper


class WanstallsScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        # TODO: implement. See module docstring for why this is stubbed.
        raise NotImplementedError("Wanstalls scraper not implemented: DNS did not resolve during development. Confirm the current domain, then implement.")


SCRAPER = WanstallsScraper
