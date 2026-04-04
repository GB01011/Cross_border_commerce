from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.schemas.multimodal import MultimodalDiagnosticsResponse, MultimodalRebuildResponse, MultimodalSearchResponse
from app.services.multimodal_service import multimodal_service

router = APIRouter()


@router.post("/index/rebuild", response_model=MultimodalRebuildResponse)
def rebuild_image_index(
    limit: int | None = Form(default=None),
    mode: str = Form(default="all"),
    product_ids: str | None = Form(default=None),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> MultimodalRebuildResponse:
    parsed_ids: list[int] = []
    if product_ids:
        for x in product_ids.split(","):
            x = x.strip()
            if x.isdigit() and int(x) > 0:
                parsed_ids.append(int(x))
    try:
        payload = multimodal_service.rebuild_index(db, limit=limit, mode=mode, product_ids=parsed_ids or None)
        return MultimodalRebuildResponse(**payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rebuild failed: {exc}") from exc


@router.post("/index/upsert", response_model=MultimodalRebuildResponse)
def upsert_image_index(
    product_ids: str = Form(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> MultimodalRebuildResponse:
    parsed_ids = [int(x.strip()) for x in product_ids.split(",") if x.strip().isdigit() and int(x.strip()) > 0]
    if not parsed_ids:
        raise HTTPException(status_code=400, detail="product_ids is required, example: 1,2,3")
    try:
        payload = multimodal_service.rebuild_index(db, mode="changed", product_ids=parsed_ids)
        return MultimodalRebuildResponse(**payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Upsert failed: {exc}") from exc


@router.get("/diagnostics", response_model=MultimodalDiagnosticsResponse)
def diagnostics(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> MultimodalDiagnosticsResponse:
    payload = multimodal_service.diagnostics(db)
    return MultimodalDiagnosticsResponse(**payload)


@router.post("/search-image", response_model=MultimodalSearchResponse)
async def search_similar_image(
    image: UploadFile = File(...),
    top_k: int = Form(default=8),
    offset: int = Form(default=0),
    threshold: float = Form(default=0.2),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> MultimodalSearchResponse:
    if top_k < 1 or top_k > 50:
        raise HTTPException(status_code=400, detail="top_k must be between 1 and 50")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be >= 0")
    if threshold < -1 or threshold > 1:
        raise HTTPException(status_code=400, detail="threshold must be between -1 and 1")

    payload = await image.read()
    if not payload:
        raise HTTPException(status_code=400, detail="image file is empty")

    try:
        data = multimodal_service.search(
            db,
            image_payload=payload,
            top_k=top_k,
            threshold=threshold,
            offset=offset,
        )
        return MultimodalSearchResponse(**data)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Search failed: {exc}") from exc
