from __future__ import annotations

import json
import subprocess
import sys

from app.core.config import settings


class ScrapyAdapter:
    def crawl(
        self,
        asin_inputs: list[str],
        link_inputs: list[str],
        keyword_inputs: list[str],
        max_items: int,
        retry_times: int,
    ) -> list[dict]:
        del retry_times
        payload = {
            "asin_inputs": asin_inputs,
            "link_inputs": link_inputs,
            "keyword_inputs": keyword_inputs,
            "max_items": max_items,
            "user_agent": settings.competitor_scrapy_user_agent,
        }

        cmd = [sys.executable, "-m", "app.services.scrapy_runner"]
        proc = subprocess.run(
            cmd,
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=settings.competitor_scrapy_timeout_seconds,
        )

        stdout = (proc.stdout or "").strip()
        if not stdout:
            raise RuntimeError(proc.stderr.strip() or "scrapy runner returned empty output")

        result = json.loads(stdout)
        items = result.get("items") or []
        errors = result.get("errors") or []

        if proc.returncode != 0 and errors:
            raise RuntimeError(f"scrapy failed: {errors[0]}")
        return items[:max_items]


scrapy_adapter = ScrapyAdapter()
