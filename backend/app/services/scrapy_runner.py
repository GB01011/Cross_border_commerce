from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import scrapy
from scrapy.crawler import CrawlerProcess


class OneShotAmazonSpider(scrapy.Spider):
    name = "oneshot_amazon"

    def __init__(
        self,
        asin_inputs: list[str],
        link_inputs: list[str],
        keyword_inputs: list[str],
        max_items: int,
        user_agent: str,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._asin_inputs = asin_inputs
        self._link_inputs = link_inputs
        self._keyword_inputs = keyword_inputs
        self._max_items = max_items
        self._user_agent = user_agent
        self.items: list[dict] = []

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _guess_asin(url: str) -> str | None:
        # Match common amazon product URL patterns.
        m = re.search(r"/dp/([A-Z0-9]{10})", url, flags=re.IGNORECASE)
        if m:
            return m.group(1).upper()
        return None

    def start_requests(self):
        seeds: list[tuple[str, str | None]] = []
        for asin in self._asin_inputs:
            seeds.append((f"https://www.amazon.com/dp/{asin}", asin))
        for link in self._link_inputs:
            seeds.append((link, None))
        for keyword in self._keyword_inputs:
            seeds.append((f"https://www.amazon.com/s?k={keyword}", None))

        for url, asin in seeds[: self._max_items]:
            yield scrapy.Request(
                url,
                callback=self.parse,
                headers={"User-Agent": self._user_agent},
                meta={"seed_asin": asin},
                dont_filter=True,
            )

    def parse(self, response: scrapy.http.Response):
        if len(self.items) >= self._max_items:
            return

        title = (response.css("title::text").get() or "").strip() or response.url
        image = response.css("meta[property='og:image']::attr(content)").get()
        asin = response.meta.get("seed_asin") or self._guess_asin(response.url)

        keyword = None
        try:
            query = parse_qs(urlparse(response.url).query)
            keyword = (query.get("k") or [None])[0]
        except Exception:
            keyword = None

        self.items.append(
            {
                "asin": asin,
                "title": title,
                "price": None,
                "rating": None,
                "review_count": None,
                "main_image": image,
                "category": None,
                "source_url": response.url,
                "keyword": keyword,
                "captured_at": self._now_iso(),
            }
        )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        asin_inputs = [str(x).strip() for x in payload.get("asin_inputs", []) if str(x).strip()]
        link_inputs = [str(x).strip() for x in payload.get("link_inputs", []) if str(x).strip()]
        keyword_inputs = [str(x).strip() for x in payload.get("keyword_inputs", []) if str(x).strip()]
        max_items = int(payload.get("max_items", 20) or 20)
        user_agent = str(payload.get("user_agent") or "Mozilla/5.0")

        spider = OneShotAmazonSpider(
            asin_inputs=asin_inputs,
            link_inputs=link_inputs,
            keyword_inputs=keyword_inputs,
            max_items=max_items,
            user_agent=user_agent,
        )

        process = CrawlerProcess(
            settings={
                "LOG_ENABLED": False,
                "ROBOTSTXT_OBEY": False,
                "DOWNLOAD_TIMEOUT": 10,
                "RETRY_ENABLED": False,
                "USER_AGENT": user_agent,
            }
        )
        process.crawl(spider)
        process.start()

        print(json.dumps({"items": spider.items, "errors": []}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"items": [], "errors": [str(exc)]}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
