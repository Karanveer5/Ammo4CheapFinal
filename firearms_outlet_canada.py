"""Firearms Outlet Canada -- BigCommerce Stencil, server-rendered HTML.

Category pages list products in <li class="product"> cards with title, price,
link and image all present in the raw HTML (no JS needed). Calibre and round
count come straight out of the descriptive title, e.g.
"Remington Golden Saber - 9mm, 124gr, BJHP, +P, Box of 25".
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

log = logging.getLogger("scraping.firearms_outlet_canada")


class FirearmsOutletCanadaScraper(Scraper):
    def parse_listings(self) -> Iterable[RawProduct]:
        seen_urls = set()
        for category in self.categories:
            for page in range(1, settings.max_pages_per_category + 1):
                url = category if page == 1 else f"{category}?page={page}"
                html = self.fetch(url)
                soup = BeautifulSoup(html, "html.parser")
                cards = soup.select("li.product")
                if not cards:
                    break
                new_on_page = 0
                for card in cards:
                    title_a = card.select_one("h2.card-title a")
                    if not title_a:
                        continue
                    link = title_a.get("href", "").strip()
                    if not link:
                        continue
                    link = urljoin(self.base_url, link)
                    if link in seen_urls:
                        continue
                    seen_urls.add(link)
                    new_on_page += 1

                    title = title_a.get_text(" ", strip=True)

                    price_el = card.select_one("span.price--withoutTax") or card.select_one("span.price")
                    price = parse_price(price_el.get_text()) if price_el else None

                    img = card.select_one("img.card-image")
                    image_url = None
                    if img:
                        cand = img.get("data-src") or img.get("src")
                        if cand and "loading.svg" not in cand:
                            image_url = cand

                    out_of_stock = "out of stock" in card.get_text(" ", strip=True).lower()

                    yield RawProduct(
                        title=title,
                        price=price,
                        product_url=link,
                        image_url=image_url,
                        description=title,
                        in_stock=not out_of_stock,
                    )
                if new_on_page == 0:
                    break


SCRAPER = FirearmsOutletCanadaScraper
