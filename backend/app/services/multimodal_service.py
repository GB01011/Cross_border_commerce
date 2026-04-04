from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import perf_counter

import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.multimodal import ProductImageEmbedding
from app.models.product import Product


class MultimodalService:
    _model_lock = Lock()
    _model_bundle: tuple | None = None
    _query_cache_lock = Lock()
    _query_embedding_cache: dict[str, list[float]] = {}
    _cache_max_size = 128

    @classmethod
    def _get_model_bundle(cls):
        with cls._model_lock:
            if cls._model_bundle is not None:
                return cls._model_bundle

            # Lazy import keeps backend import-safe even when open-clip/torch is not installed yet.
            import open_clip  # type: ignore
            import torch  # type: ignore

            model, _, preprocess = open_clip.create_model_and_transforms(
                settings.clip_model_name,
                pretrained=settings.clip_pretrained_name,
            )
            device = settings.clip_device
            if device == "auto":
                device = "cuda" if torch.cuda.is_available() else "cpu"

            model.eval()
            model = model.to(device)
            cls._model_bundle = (model, preprocess, device, torch)
            return cls._model_bundle

    @staticmethod
    def _resolve_local_path(image_url: str | None) -> Path | None:
        if not image_url:
            return None

        media_root = Path(settings.media_root).resolve()
        base = settings.media_base_url.rstrip("/")
        if image_url.startswith(base + "/"):
            relative = image_url.removeprefix(base + "/")
            candidate = (media_root / relative).resolve()
            if candidate.exists() and media_root in candidate.parents:
                return candidate

        candidate = Path(image_url)
        if candidate.exists():
            return candidate.resolve()

        return None

    @classmethod
    def embed_image_bytes(cls, payload: bytes) -> list[float]:
        try:
            model, preprocess, device, torch = cls._get_model_bundle()
            with Image.open(BytesIO(payload)) as img:
                rgb = img.convert("RGB")
                tensor = preprocess(rgb).unsqueeze(0).to(device)

            with torch.no_grad():
                features = model.encode_image(tensor)
                features = features / features.norm(dim=-1, keepdim=True)
                vector = features[0].detach().cpu().numpy().astype(float)
            return vector.tolist()
        except Exception:
            # Fallback path keeps feature available when open_clip/torch is not installed.
            with Image.open(BytesIO(payload)) as img:
                gray = img.convert("L").resize((16, 16))
                arr = np.asarray(gray, dtype=float).reshape(-1)
            norm = float(np.linalg.norm(arr))
            if norm > 0:
                arr = arr / norm
            return arr.tolist()

    @classmethod
    def _embed_query_with_cache(cls, payload: bytes) -> tuple[list[float], bool]:
        key = hashlib.sha256(payload).hexdigest()
        with cls._query_cache_lock:
            cached = cls._query_embedding_cache.get(key)
            if cached is not None:
                return cached, True

        vector = cls.embed_image_bytes(payload)
        with cls._query_cache_lock:
            cls._query_embedding_cache[key] = vector
            if len(cls._query_embedding_cache) > cls._cache_max_size:
                # Drop oldest inserted key to keep cache bounded.
                oldest = next(iter(cls._query_embedding_cache.keys()))
                cls._query_embedding_cache.pop(oldest, None)
        return vector, False

    @classmethod
    def embed_image_file(cls, image_path: Path) -> list[float]:
        return cls.embed_image_bytes(image_path.read_bytes())

    @staticmethod
    def _pick_product_image(product: Product) -> str | None:
        if product.main_image_url:
            return product.main_image_url
        if product.image_urls and isinstance(product.image_urls, list) and product.image_urls:
            return str(product.image_urls[0])
        return None

    def rebuild_index(
        self,
        db: Session,
        *,
        limit: int | None = None,
        mode: str = "all",
        product_ids: list[int] | None = None,
    ) -> dict:
        query = db.query(Product).filter(Product.deleted_at.is_(None)).order_by(Product.id.asc())
        if product_ids:
            query = query.filter(Product.id.in_(product_ids))
        if limit and limit > 0:
            query = query.limit(limit)
        products = query.all()

        mode = (mode or "all").strip().lower()
        if mode not in {"all", "missing", "changed"}:
            mode = "all"

        embedding_by_product = {
            row.product_id: row
            for row in db.query(ProductImageEmbedding)
            .filter(ProductImageEmbedding.product_id.in_([p.id for p in products]))
            .all()
        }

        indexed = 0
        skipped = 0
        failed = 0
        processed = 0
        errors: list[str] = []

        for p in products:
            image_url = self._pick_product_image(p)
            local_path = self._resolve_local_path(image_url)
            if not local_path:
                skipped += 1
                continue

            existing = embedding_by_product.get(p.id)
            should_process = True
            if mode == "missing" and existing is not None:
                should_process = False
            if mode == "changed" and existing is not None:
                same_source = (existing.image_url == (image_url or ""))
                same_model = existing.model_name == settings.clip_model_name and existing.pretrained_name == settings.clip_pretrained_name
                if same_source and same_model:
                    should_process = False
            if not should_process:
                skipped += 1
                continue

            try:
                processed += 1
                vector = self.embed_image_file(local_path)
                arr = np.array(vector, dtype=float)
                norm = float(np.linalg.norm(arr))
                if norm <= 0:
                    raise ValueError("zero vector")

                entity = existing
                if entity is None:
                    entity = ProductImageEmbedding(
                        product_id=p.id,
                        image_url=image_url or "",
                        model_name=settings.clip_model_name,
                        pretrained_name=settings.clip_pretrained_name,
                        embedding=vector,
                        vector_norm=norm,
                    )
                    db.add(entity)
                    embedding_by_product[p.id] = entity
                else:
                    entity.image_url = image_url or ""
                    entity.model_name = settings.clip_model_name
                    entity.pretrained_name = settings.clip_pretrained_name
                    entity.embedding = vector
                    entity.vector_norm = norm
                indexed += 1
            except Exception as exc:
                failed += 1
                errors.append(f"product#{p.id}: {exc}")

        db.commit()
        return {
            "mode": mode,
            "total_products": len(products),
            "processed": processed,
            "indexed": indexed,
            "skipped": skipped,
            "failed": failed,
            "errors": errors[:30],
        }

    def search(
        self,
        db: Session,
        *,
        image_payload: bytes,
        top_k: int,
        threshold: float,
        offset: int,
    ) -> dict:
        start = perf_counter()
        vec_list, cache_hit = self._embed_query_with_cache(image_payload)
        query_vec = np.array(vec_list, dtype=float)
        query_norm = float(np.linalg.norm(query_vec))
        if query_norm <= 0:
            return {
                "top_k": top_k,
                "offset": offset,
                "threshold": threshold,
                "count": 0,
                "total_candidates": 0,
                "cache_hit": cache_hit,
                "elapsed_ms": int((perf_counter() - start) * 1000),
                "items": [],
            }

        rows = db.query(ProductImageEmbedding, Product).join(Product, Product.id == ProductImageEmbedding.product_id).all()
        scored: list[tuple[float, Product]] = []

        for emb, prod in rows:
            if not emb.embedding or emb.vector_norm <= 0:
                continue
            vec = np.array(emb.embedding, dtype=float)
            sim = float(np.dot(query_vec, vec) / (query_norm * float(emb.vector_norm)))
            if sim >= threshold:
                scored.append((sim, prod))

        scored.sort(key=lambda x: x[0], reverse=True)
        total = len(scored)
        sliced = scored[offset : offset + top_k]
        items = [
            {
                "product_id": p.id,
                "sku_code": p.sku_code,
                "title_zh": p.title_zh,
                "image_url": p.main_image_url,
                "similarity": round(sim, 6),
            }
            for sim, p in sliced
        ]

        return {
            "top_k": top_k,
            "offset": offset,
            "threshold": threshold,
            "count": len(items),
            "total_candidates": total,
            "cache_hit": cache_hit,
            "elapsed_ms": int((perf_counter() - start) * 1000),
            "items": items,
        }

    def diagnostics(self, db: Session) -> dict:
        open_clip_ready = True
        fallback_mode = "open_clip"
        try:
            self._get_model_bundle()
        except Exception:
            open_clip_ready = False
            fallback_mode = "lightweight"

        indexed_count = db.query(ProductImageEmbedding).count()
        with self._query_cache_lock:
            cache_size = len(self._query_embedding_cache)
        return {
            "open_clip_ready": open_clip_ready,
            "indexed_count": indexed_count,
            "model_name": settings.clip_model_name if open_clip_ready else f"{settings.clip_model_name}({fallback_mode})",
            "pretrained_name": settings.clip_pretrained_name,
            "query_cache_size": cache_size,
        }


multimodal_service = MultimodalService()
