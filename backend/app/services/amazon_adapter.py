from __future__ import annotations

from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup


class AmazonAdapter:
    def crawl(
        self,
        asin_inputs: list[str],
        link_inputs: list[str],
        keyword_inputs: list[str],
        max_items: int,
        retry_times: int,
        use_playwright: bool = False,
    ) -> list[dict]:
        items: list[dict] = []

        for asin in asin_inputs:
            if len(items) >= max_items:
                break
            items.append(
                {
                    "asin": asin,
                    "title": f"Amazon Product {asin}",
                    "price": None,
                    "rating": None,
                    "review_count": None,
                    "main_image": None,
                    "category": None,
                    "source_url": f"https://www.amazon.com/dp/{asin}",
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
            )

        for link in link_inputs:
            if len(items) >= max_items:
                break
            if use_playwright:
                item = self._try_extract_with_playwright(link, retry_times)
            else:
                item = self._try_extract_from_link(link, retry_times)
            items.append(item)

        for keyword in keyword_inputs:
            if len(items) >= max_items:
                break
            items.append(
                {
                    "asin": None,
                    "title": f"Keyword Probe: {keyword}",
                    "price": None,
                    "rating": None,
                    "review_count": None,
                    "main_image": None,
                    "category": None,
                    "source_url": f"https://www.amazon.com/s?k={keyword}",
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
            )

        return items[:max_items]

    def _try_extract_with_playwright(self, link: str, retry_times: int) -> dict:
        for _ in range(retry_times + 1):
            try:
                from playwright.sync_api import sync_playwright  # type: ignore

                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    page = browser.new_page()
                    page.goto(link, timeout=10000)
                    title = page.title() or link
                    browser.close()
                return {
                    "asin": None,
                    "title": title,
                    "price": None,
                    "rating": None,
                    "review_count": None,
                    "main_image": None,
                    "category": None,
                    "source_url": link,
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception:
                continue

        return self._try_extract_from_link(link, retry_times)

    def _try_extract_from_link(self, link: str, retry_times: int) -> dict:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            )
        }
        for _ in range(retry_times + 1):
            try:
                response = requests.get(link, timeout=6, headers=headers)
                if response.status_code != 200:
                    continue
                soup = BeautifulSoup(response.text, "html.parser")
                title = soup.title.text.strip() if soup.title else link
                return {
                    "asin": None,
                    "title": title,
                    "price": None,
                    "rating": None,
                    "review_count": None,
                    "main_image": None,
                    "category": None,
                    "source_url": link,
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception:
                continue

        return {
            "asin": None,
            "title": "Link extraction failed",
            "price": None,
            "rating": None,
            "review_count": None,
            "main_image": None,
            "category": None,
            "source_url": link,
            "captured_at": datetime.now(timezone.utc).isoformat(),
        }


amazon_adapter = AmazonAdapter()
