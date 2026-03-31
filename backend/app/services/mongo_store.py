from datetime import datetime, timezone
import hashlib

from pymongo import MongoClient
from pymongo import UpdateOne
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.competitor_task import CompetitorSnapshotFallback


class MongoStore:
    def __init__(self) -> None:
        self._client: MongoClient | None = None

    def _get_collection(self):
        if self._client is None:
            self._client = MongoClient(settings.mongodb_url, serverSelectionTimeoutMS=2000)
        # Trigger early connection check to fail fast.
        self._client.admin.command("ping")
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
    def _normalize_item(doc: dict) -> dict:
        payload = doc.get("payload", {})
        return {
            "snapshot_id": str(doc.get("_id") or doc.get("id")),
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
            "storage": doc.get("storage", "mongo"),
        }

    def _save_fallback(self, task_id: int, run_id: int, platform: str, items: list[dict]) -> int:
        if not items:
            return 0
        db = SessionLocal()
        try:
            inserted = 0
            now = datetime.now(timezone.utc)
            for item in items:
                fp = self._fingerprint(platform, item)
                exists = (
                    db.query(CompetitorSnapshotFallback)
                    .filter(CompetitorSnapshotFallback.fingerprint == fp)
                    .first()
                )
                if exists:
                    continue
                db.add(
                    CompetitorSnapshotFallback(
                        task_id=task_id,
                        run_id=run_id,
                        platform=platform,
                        captured_at=now,
                        payload=item,
                        fingerprint=fp,
                    )
                )
                inserted += 1
            db.commit()
            return inserted
        finally:
            db.close()

    def _list_fallback(self, task_id: int | None, scope: str, page: int, size: int) -> tuple[list[dict], int]:
        db = SessionLocal()
        try:
            query = db.query(CompetitorSnapshotFallback)
            if task_id is not None:
                query = query.filter(CompetitorSnapshotFallback.task_id == task_id)

            if scope == "latest":
                latest = query.order_by(CompetitorSnapshotFallback.captured_at.desc()).first()
                if not latest:
                    return [], 0
                query = query.filter(CompetitorSnapshotFallback.run_id == latest.run_id)

            total = query.count()
            rows = (
                query.order_by(CompetitorSnapshotFallback.captured_at.desc())
                .offset((page - 1) * size)
                .limit(size)
                .all()
            )
            items = [
                self._normalize_item(
                    {
                        "id": row.id,
                        "task_id": row.task_id,
                        "run_id": row.run_id,
                        "platform": row.platform,
                        "captured_at": row.captured_at,
                        "payload": row.payload,
                        "storage": "fallback",
                    }
                )
                for row in rows
            ]
            return items, total
        finally:
            db.close()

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

        try:
            collection = self._get_collection()
            result = collection.bulk_write(operations, ordered=False)
            return result.upserted_count
        except Exception:
            return self._save_fallback(task_id, run_id, platform, items)

    def list_snapshots(
        self,
        task_id: int | None,
        scope: str,
        page: int,
        size: int,
    ) -> tuple[list[dict], int]:
        try:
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

            items: list[dict] = [self._normalize_item(doc) for doc in cursor]
            return items, total
        except Exception:
            return self._list_fallback(task_id=task_id, scope=scope, page=page, size=size)


mongo_store = MongoStore()
