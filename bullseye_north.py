"""Bullseye North -- custom store, server-rendered HTML.

Products are <article class="productListing"> cards. The <span class="name">
carries the full descriptive title (calibre + round count), e.g.
"Sellier & Bollot c.300 AAC 200 Gr Subsonic - Box of 20 Rounds".

NOTE: this site soft-rate-limits bursts (connection refused after rapid hits).
The shared HTTP client throttles per-domain, which keeps us under that limit.
"""
from __future__ import annotations

import logging
from typing import Iterable
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..config import settings
from ..parsing import parse_price
from . import http
from .base import RawProduct, Scraper

log = logging.getLogger("scraping.bullseye_north")


class BullseyeNorthScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        seen_urls = set()
        for category in self.categories:
            for page in range(1, settings.max_pages_per_category + 1):
                sep = "&" if "?" in category else "?"
                url = category if page == 1 else f"{category}{sep}page={page}"
                html = self.fetch(url)
                soup = BeautifulSoup(html, "html.parser")
                cards = soup.select("article.productListing")
                if not cards:
                    break
                new_on_page = 0
                for card in cards:
                    link_a = card.select_one("a.product")
                    if not link_a:
                        continue
                    link = urljoin(self.base_url, link_a.get("href", "").strip())
                    if not link or link in seen_urls:
                        continue
                    seen_urls.add(link)
                    new_on_page += 1

                    name_el = card.select_one("span.name")
                    title = (name_el.get_text(" ", strip=True) if name_el
                             else link_a.get("title", "").strip())

                    price_el = card.select_one("strong.itemPrice") or card.select_one(".itemPrice")
                    price = parse_price(price_el.get_text()) if price_el else None

                    img = card.select_one("span.image img") or card.select_one("img")
                    image_url = urljoin(self.base_url, img.get("src")) if img and img.get("src") else None

                    stock_el = card.select_one("span.stock")
                    in_stock = None
                    if stock_el:
                        in_stock = "out" not in stock_el.get_text(strip=True).lower()

                    yield RawProduct(
                        title=title,
                        price=price,
                        product_url=link,
                        image_url=image_url,
                        description=title,
                        in_stock=in_stock,
                    )
                if new_on_page == 0:
                    break


SCRAPER = BullseyeNorthScraper
