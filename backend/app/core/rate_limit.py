from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self._lock = threading.Lock()
        self._records: dict[str, deque[float]] = {}

    @staticmethod
    def _key(request: Request) -> str:
        ip = request.client.host if request.client else "unknown"
        return f"{ip}:{request.url.path}"

    async def dispatch(self, request: Request, call_next):
        if request.method in {"OPTIONS", "HEAD"}:
            return await call_next(request)
        if request.url.path.endswith("/health/live") or request.url.path.endswith("/health/ready"):
            return await call_next(request)

        window = 60.0
        max_hits = max(1, settings.api_rate_limit_per_minute)
        now = time.time()
        key = self._key(request)

        with self._lock:
            bucket = self._records.get(key)
            if bucket is None:
                bucket = deque()
                self._records[key] = bucket

            while bucket and (now - bucket[0]) > window:
                bucket.popleft()

            if len(bucket) >= max_hits:
                return JSONResponse(
                    status_code=429,
                    content={"detail": f"Too many requests, limit={max_hits}/min"},
                )

            bucket.append(now)

        return await call_next(request)
