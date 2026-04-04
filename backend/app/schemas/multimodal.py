from pydantic import BaseModel


class MultimodalRebuildResponse(BaseModel):
    mode: str
    total_products: int
    processed: int
    indexed: int
    skipped: int
    failed: int
    errors: list[str]


class SimilarImageItem(BaseModel):
    product_id: int
    sku_code: str
    title_zh: str
    image_url: str | None = None
    similarity: float


class MultimodalSearchResponse(BaseModel):
    top_k: int
    offset: int
    threshold: float
    count: int
    total_candidates: int
    cache_hit: bool
    elapsed_ms: int
    items: list[SimilarImageItem]


class MultimodalDiagnosticsResponse(BaseModel):
    open_clip_ready: bool
    indexed_count: int
    model_name: str
    pretrained_name: str
    query_cache_size: int
