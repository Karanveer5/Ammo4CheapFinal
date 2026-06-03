"""Reliable Gun -- nopCommerce, server-rendered HTML.

Products are <div class="product-item"> cards. The visible title is generic
("Aguila Pistol Ammunition") but a <div class="description"> sibling carries the
real spec string with calibre, grain, bullet type and round count, e.g.
"380 Auto, 95gr, Full Metal Jacket, 50rds Box". We combine both for parsing.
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

log = logging.getLogger("scraping.reliable_gun")


class ReliableGunScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        seen_urls = set()
        for category in self.categories:
            for page in range(1, settings.max_pages_per_category + 1):
                sep = "&" if "?" in category else "?"
                url = category if page == 1 else f"{category}{sep}pagenumber={page}"
                html = self.fetch(url)
                soup = BeautifulSoup(html, "html.parser")
                cards = soup.select("div.product-item")
                if not cards:
                    break
                new_on_page = 0
                for card in cards:
                    title_a = card.select_one("h2.product-title a") or card.select_one(".product-title a")
                    if not title_a:
                        continue
                    link = urljoin(self.base_url, title_a.get("href", "").strip())
                    if not link or link in seen_urls:
                        continue
                    seen_urls.add(link)
                    new_on_page += 1

                    title = title_a.get_text(" ", strip=True)
                    desc_el = card.select_one("div.description")
                    description = desc_el.get_text(" ", strip=True) if desc_el else ""

                    price_el = (card.select_one("span.price.actual-price")
                                or card.select_one(".actual-price")
                                or card.select_one("span.price"))
                    price = parse_price(price_el.get_text()) if price_el else None

                    img = card.select_one("div.picture img") or card.select_one("img")
                    image_url = None
                    if img:
                        image_url = img.get("data-src") or img.get("src")
                        if image_url:
                            image_url = urljoin(self.base_url, image_url)

                    yield RawProduct(
                        title=title,
                        price=price,
                        product_url=link,
                        image_url=image_url,
                        description=description,
                    )
                if new_on_page == 0:
                    break


SCRAPER = ReliableGunScraper
