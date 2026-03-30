from datetime import datetime, timezone
import hashlib

from pymongo import MongoClient
from pymongo import UpdateOne
from pymongo.errors import PyMongoError

from app.core.config import settings


class MongoStore:
    def __init__(self) -> None:
        self._client: MongoClient | None = None

    def _get_collection(self):
        if self._client is None:
            self._client = MongoClient(settings.mongodb_url, serverSelectionTimeoutMS=2000)
        db = self._client[settings.mongodb_db_name]
        collection = db["competitor_snapshots"]
        try:
            collection.create_index(
                "fingerprint",
                unique=True,
                partialFilterExpression={"fingerprint": {"$type": "string"}},
            )
        except PyMongoError:
            # If legacy data/index state conflicts, keep service available and rely on app-layer dedup.
            pass
        collection.create_index([("task_id", -1), ("captured_at", -1)])
        return collection

    @staticmethod
    def _fingerprint(platform: str, item: dict) -> str:
        base = "|".join(
            [
                platform,
                str(item.get("asin") or ""),
                str(item.get("source_url") or ""),
                str(item.get("title") or ""),
            ]
        )
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    def save_snapshots(self, task_id: int, run_id: int, platform: str, items: list[dict]) -> int:
        if not items:
            return 0

        operations = []
        now = datetime.now(timezone.utc)
        for item in items:
            docs = {
                "task_id": task_id,
                "run_id": run_id,
                "platform": platform,
                "captured_at": now,
                "payload": item,
                "fingerprint": self._fingerprint(platform, item),
            }
            operations.append(
                UpdateOne(
                    {"fingerprint": docs["fingerprint"]},
                    {"$setOnInsert": docs},
                    upsert=True,
                )
            )

        collection = self._get_collection()
        result = collection.bulk_write(operations, ordered=False)
        return result.upserted_count

    def list_snapshots(
        self,
        task_id: int | None,
        scope: str,
        page: int,
        size: int,
    ) -> tuple[list[dict], int]:
        collection = self._get_collection()
        query: dict = {}
        if task_id is not None:
            query["task_id"] = task_id

        if scope == "latest":
            latest = collection.find(query, {"run_id": 1, "captured_at": 1}).sort("captured_at", -1).limit(1)
            latest_docs = list(latest)
            if not latest_docs:
                return [], 0
            query["run_id"] = latest_docs[0]["run_id"]

        total = collection.count_documents(query)
        cursor = (
            collection.find(query)
            .sort("captured_at", -1)
            .skip((page - 1) * size)
            .limit(size)
        )

        items: list[dict] = []
        for doc in cursor:
            payload = doc.get("payload", {})
            items.append(
                {
                    "snapshot_id": str(doc.get("_id")),
                    "task_id": doc.get("task_id"),
                    "run_id": doc.get("run_id"),
                    "platform": doc.get("platform"),
                    "captured_at": doc.get("captured_at"),
                    "asin": payload.get("asin"),
                    "title": payload.get("title"),
                    "price": payload.get("price"),
                    "rating": payload.get("rating"),
                    "review_count": payload.get("review_count"),
                    "main_image": payload.get("main_image"),
                    "category": payload.get("category"),
                    "source_url": payload.get("source_url"),
                }
            )

        return items, total


mongo_store = MongoStore()
