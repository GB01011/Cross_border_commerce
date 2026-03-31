from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from io import BytesIO
from io import StringIO
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.ai_generation import ImportMappingTemplate
from app.models.product import Product
from app.schemas.product import (
    ImportCommitRequest,
    ImportPreviewResponse,
    ImportProductsResponse,
    ImportTemplateCreateRequest,
    ImportTemplateOut,
    ProductCreate,
    ProductListResponse,
    ProductOut,
    ProductUpdate,
    StatusFilterType,
    UploadImageResponse,
)

router = APIRouter()

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
STATUS_MAP = {
    "在售": "active",
    "已下架": "inactive",
    "停售": "inactive",
}


def _parse_row(raw: dict, mapping: dict[str, str] | None = None) -> ProductCreate:
    normalized: dict = {}
    field_aliases = {
        "sku_code": ["sku_code", "sku", "SKU", "商品SKU"],
        "title_zh": ["title_zh", "title", "标题", "商品标题"],
        "title_en": ["title_en", "英文标题"],
        "price": ["price", "价格"],
        "currency": ["currency", "币种"],
        "stock": ["stock", "库存"],
        "status": ["status", "状态"],
        "main_image_url": ["main_image_url", "main_image", "主图", "主图链接"],
        "description": ["description", "描述"],
        "image_urls": ["image_urls", "图片列表"],
    }

    if mapping:
        for target, source in mapping.items():
            if source in raw and raw[source] not in (None, ""):
                normalized[target] = raw[source]
    else:
        for target, aliases in field_aliases.items():
            for alias in aliases:
                if alias in raw and raw[alias] not in (None, ""):
                    normalized[target] = raw[alias]
                    break

    if "status" in normalized:
        status_value = str(normalized["status"]).strip().lower()
        normalized["status"] = STATUS_MAP.get(status_value, status_value)

    if "currency" in normalized:
        normalized["currency"] = str(normalized["currency"]).upper()

    if "image_urls" in normalized and isinstance(normalized["image_urls"], str):
        normalized["image_urls"] = [item.strip() for item in normalized["image_urls"].split(";") if item.strip()]

    return ProductCreate(**normalized)


def _suggest_mapping(headers: list[str]) -> dict[str, str]:
    aliases = {
        "sku_code": ["sku_code", "sku", "SKU", "商品SKU"],
        "title_zh": ["title_zh", "title", "标题", "商品标题"],
        "title_en": ["title_en", "英文标题"],
        "price": ["price", "价格"],
        "currency": ["currency", "币种"],
        "stock": ["stock", "库存"],
        "status": ["status", "状态"],
        "main_image_url": ["main_image_url", "main_image", "主图", "主图链接"],
        "description": ["description", "描述"],
        "image_urls": ["image_urls", "图片列表"],
    }
    mapping: dict[str, str] = {}
    for target, options in aliases.items():
        for opt in options:
            if opt in headers:
                mapping[target] = opt
                break
    return mapping


def _load_rows_from_file(file_name: str, file_bytes: bytes) -> list[dict]:
    suffix = Path(file_name).suffix.lower()
    if suffix in {".csv", ".txt"}:
        try:
            text = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = file_bytes.decode("gb18030")
        reader = csv.DictReader(StringIO(text))
        return [dict(row) for row in reader]

    if suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(BytesIO(file_bytes))
        return df.fillna("").to_dict(orient="records")

    if suffix == ".json":
        data = json.loads(file_bytes.decode("utf-8"))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise HTTPException(status_code=400, detail="JSON 文件必须是对象或对象数组")
        return [dict(item) for item in data]

    raise HTTPException(
        status_code=400,
        detail="暂不支持该文件格式，请使用 csv/xlsx/xls/json",
    )


def _to_entity(payload: ProductCreate) -> Product:
    return Product(
        sku_code=payload.sku_code,
        title_zh=payload.title_zh,
        title_en=payload.title_en,
        price=payload.price,
        currency=payload.currency,
        stock=payload.stock,
        status=payload.status,
        main_image_url=payload.main_image_url,
        image_urls=payload.image_urls,
        description=payload.description,
    )


def _export_failed_rows(failed_rows: list[dict]) -> str | None:
    if not failed_rows:
        return None

    base_path = Path(settings.media_root).resolve()
    target_dir = base_path / "import_failures"
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"failed_rows_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.csv"
    target = target_dir / name

    headers = ["row_index", "error", "raw"]
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for row in failed_rows:
            writer.writerow(
                {
                    "row_index": row.get("row_index"),
                    "error": row.get("error"),
                    "raw": json.dumps(row.get("raw"), ensure_ascii=False),
                }
            )

    relative = target.relative_to(base_path).as_posix()
    return f"{settings.media_base_url.rstrip('/')}/{relative}"


@router.get("", response_model=ProductListResponse)
def list_products(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    search: str | None = None,
    status_filter: StatusFilterType = Query(default="all", alias="status"),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProductListResponse:
    query = db.query(Product).filter(Product.deleted_at.is_(None))

    if search:
        like_text = f"%{search}%"
        query = query.filter(
            or_(
                Product.sku_code.ilike(like_text),
                Product.title_zh.ilike(like_text),
                Product.title_en.ilike(like_text),
            )
        )

    if status_filter != "all":
        query = query.filter(Product.status == status_filter)

    total = query.count()
    items = (
        query.order_by(Product.id.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return ProductListResponse(items=items, total=total, page=page, size=size)


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProductOut:
    entity = _to_entity(payload)
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.put("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProductOut:
    entity = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if entity is None:
        raise HTTPException(status_code=404, detail="Product not found")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(entity, key, value)

    db.commit()
    db.refresh(entity)
    return entity


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> Response:
    entity = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if entity is None:
        raise HTTPException(status_code=404, detail="Product not found")

    entity.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/upload-image", response_model=UploadImageResponse)
async def upload_image(
    file: UploadFile = File(...),
    _: str = Depends(get_current_user),
) -> UploadImageResponse:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="仅支持 jpg/jpeg/png/webp")

    content = await file.read()
    max_size = settings.upload_max_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail=f"文件超过 {settings.upload_max_mb}MB 限制")

    base_path = Path(settings.media_root).resolve()
    today = datetime.now().strftime("%Y%m%d")
    file_name = f"product_{today}_{datetime.now().strftime('%H%M%S%f')}{suffix}"
    target_dir = base_path / "products" / today
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / file_name
    target_path.write_bytes(content)

    relative = target_path.relative_to(base_path).as_posix()
    file_url = f"{settings.media_base_url.rstrip('/')}/{relative}"
    return UploadImageResponse(file_url=file_url)


@router.post("/import", response_model=ImportProductsResponse)
async def import_products(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ImportProductsResponse:
    content = await file.read()
    rows = _load_rows_from_file(file.filename or "", content)

    created_count = 0
    failed_rows: list[str] = []
    failed_details: list[dict] = []

    for idx, row in enumerate(rows, start=1):
        try:
            payload = _parse_row(row)
            entity = _to_entity(payload)
            db.add(entity)
            created_count += 1
        except Exception as exc:
            failed_rows.append(f"第{idx}行失败: {exc}")
            failed_details.append({"row_index": idx, "error": str(exc), "raw": row})

    db.commit()
    failed_file_url = _export_failed_rows(failed_details)
    return ImportProductsResponse(created_count=created_count, failed_rows=failed_rows, failed_file_url=failed_file_url)


@router.post("/import/preview", response_model=ImportPreviewResponse)
async def preview_import_products(
    file: UploadFile = File(...),
    _: str = Depends(get_current_user),
) -> ImportPreviewResponse:
    content = await file.read()
    rows = _load_rows_from_file(file.filename or "", content)
    if not rows:
        raise HTTPException(status_code=400, detail="文件中没有可导入数据")

    headers = list(rows[0].keys())
    sample = rows[: min(20, len(rows))]
    mapping = _suggest_mapping(headers)
    return ImportPreviewResponse(headers=headers, sample_rows=sample, suggested_mapping=mapping)


@router.post("/import/commit", response_model=ImportProductsResponse)
async def commit_import_products(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ImportProductsResponse:
    try:
        mapping_payload = ImportCommitRequest.model_validate({"mapping": json.loads(mapping_json)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"mapping_json 无效: {exc}") from exc

    content = await file.read()
    rows = _load_rows_from_file(file.filename or "", content)

    created_count = 0
    failed_rows: list[str] = []
    failed_details: list[dict] = []

    for idx, row in enumerate(rows, start=1):
        try:
            payload = _parse_row(row, mapping=mapping_payload.mapping)
            db.add(_to_entity(payload))
            created_count += 1
        except Exception as exc:
            failed_rows.append(f"第{idx}行失败: {exc}")
            failed_details.append({"row_index": idx, "error": str(exc), "raw": row})

    db.commit()
    failed_file_url = _export_failed_rows(failed_details)
    return ImportProductsResponse(created_count=created_count, failed_rows=failed_rows, failed_file_url=failed_file_url)


@router.get("/import/templates", response_model=list[ImportTemplateOut])
def list_import_templates(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[ImportTemplateOut]:
    return db.query(ImportMappingTemplate).order_by(ImportMappingTemplate.id.desc()).all()


@router.post("/import/templates", response_model=ImportTemplateOut)
def create_import_template(
    payload: ImportTemplateCreateRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ImportTemplateOut:
    existing = db.query(ImportMappingTemplate).filter(ImportMappingTemplate.name == payload.name).first()
    if existing:
        existing.mapping = payload.mapping
        db.commit()
        db.refresh(existing)
        return existing

    entity = ImportMappingTemplate(name=payload.name, mapping=payload.mapping)
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity
