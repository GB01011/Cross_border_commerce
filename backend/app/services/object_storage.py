from __future__ import annotations

from datetime import timedelta
from io import BytesIO
from pathlib import Path

from app.core.config import settings


class ObjectStorageService:
    def _is_minio(self) -> bool:
        return (settings.storage_backend or "local").strip().lower() == "minio"

    def _local_save(self, object_key: str, content: bytes) -> str:
        base_path = Path(settings.media_root).resolve()
        target = (base_path / object_key).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return f"{settings.media_base_url.rstrip('/')}/{object_key}"

    def _minio_save(self, object_key: str, content: bytes, content_type: str | None) -> str:
        from minio import Minio

        client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        bucket = settings.minio_bucket
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)

        client.put_object(
            bucket_name=bucket,
            object_name=object_key,
            data=BytesIO(content),
            length=len(content),
            content_type=content_type or "application/octet-stream",
        )

        if settings.minio_public_base_url.strip():
            return f"{settings.minio_public_base_url.rstrip('/')}/{object_key}"

        return client.presigned_get_object(bucket, object_key, expires=timedelta(days=7))

    def save_bytes(self, *, object_key: str, content: bytes, content_type: str | None = None) -> str:
        if self._is_minio():
            return self._minio_save(object_key, content, content_type)
        return self._local_save(object_key, content)


object_storage = ObjectStorageService()
