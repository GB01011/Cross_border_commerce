from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.competitor_task import DataAsset
from app.schemas.competitor import DataAssetListResponse, DataAssetOut

router = APIRouter()


@router.post("/assets/upload", response_model=DataAssetOut)
async def upload_asset(
    category: str = Form(...),
    note: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> DataAssetOut:
    if category not in {"company", "other"}:
        raise HTTPException(status_code=400, detail="category 仅支持 company 或 other")

    content = await file.read()
    max_size = settings.database_upload_max_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail=f"文件超过 {settings.database_upload_max_mb}MB 限制")

    suffix = Path(file.filename or "").suffix
    base_path = Path(settings.media_root).resolve()
    today = datetime.now().strftime("%Y%m%d")
    target_dir = base_path / "database" / category / today
    target_dir.mkdir(parents=True, exist_ok=True)
    target_name = f"{category}_{datetime.now().strftime('%H%M%S%f')}{suffix}"
    target = target_dir / target_name
    target.write_bytes(content)

    relative = target.relative_to(base_path).as_posix()
    file_url = f"{settings.media_base_url.rstrip('/')}/{relative}"
    entity = DataAsset(
        category=category,
        file_name=file.filename or target_name,
        file_url=file_url,
        file_type=file.content_type,
        file_size=len(content),
        note=note,
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/assets", response_model=DataAssetListResponse)
def list_assets(
    category: str = Query(..., pattern="^(company|other)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> DataAssetListResponse:
    query = db.query(DataAsset).filter(DataAsset.category == category)
    total = query.count()
    items = query.order_by(DataAsset.id.desc()).offset((page - 1) * size).limit(size).all()
    return DataAssetListResponse(items=items, total=total, page=page, size=size)
