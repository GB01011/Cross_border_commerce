from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.product import Product
from app.models.rag_workspace import RagMessage
from app.models.system import AnalysisReport, AuditLog, ReportApplyChange
from app.schemas.report import (
    ReportApplyConfirmRequest,
    ReportApplyConfirmResponse,
    ReportApplyPreviewRequest,
    ReportApplyPreviewResponse,
    ReportCompareResponse,
    ReportCreateFromMessageRequest,
    ReportOut,
)
from app.services.runtime_cache import runtime_cache

router = APIRouter()


@router.post("/from-rag-message", response_model=ReportOut)
def create_report_from_message(
    payload: ReportCreateFromMessageRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    _: str = Depends(require_roles(["admin", "manager", "analyst"])),
) -> ReportOut:
    message = db.query(RagMessage).filter(RagMessage.id == payload.message_id, RagMessage.role == "assistant").first()
    if not message:
        raise HTTPException(status_code=404, detail="Source message not found")

    title = (payload.title or message.content[:40] or "分析报告").strip()[:200]
    entity = AnalysisReport(
        session_id=message.session_id,
        source_message_id=message.id,
        title=title,
        category=payload.category,
        summary=message.content,
        structured_json=message.structured_output,
        created_by=actor,
    )
    db.add(entity)
    db.flush()
    db.add(
        AuditLog(
            actor=actor,
            action="create_report",
            target_type="report",
            target_id=str(entity.id),
            detail_json={"message_id": message.id, "category": payload.category},
        )
    )
    db.commit()
    db.refresh(entity)
    runtime_cache.invalidate_prefix("reports:list:")
    return entity


@router.get("", response_model=list[ReportOut])
def list_reports(
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[ReportOut]:
    cache_key = f"reports:list:{category or 'all'}"
    cached = runtime_cache.get(cache_key)
    if cached is not None:
        return [ReportOut.model_validate(item) for item in cached]

    query = db.query(AnalysisReport)
    if category:
        query = query.filter(AnalysisReport.category == category)
    rows = query.order_by(AnalysisReport.updated_at.desc()).all()
    runtime_cache.set(
        cache_key,
        [ReportOut.model_validate(item).model_dump() for item in rows],
        settings.report_list_cache_ttl_seconds,
    )
    return rows


@router.get("/compare/{left_id}/{right_id}", response_model=ReportCompareResponse)
def compare_reports(
    left_id: int,
    right_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ReportCompareResponse:
    left = db.query(AnalysisReport).filter(AnalysisReport.id == left_id).first()
    right = db.query(AnalysisReport).filter(AnalysisReport.id == right_id).first()
    if not left or not right:
        raise HTTPException(status_code=404, detail="Report not found")

    l_map = left.structured_json or {}
    r_map = right.structured_json or {}
    l_keys = set(l_map.keys())
    r_keys = set(r_map.keys())

    added = sorted(list(r_keys - l_keys))
    removed = sorted(list(l_keys - r_keys))
    changed = sorted([k for k in (l_keys & r_keys) if l_map.get(k) != r_map.get(k)])

    return ReportCompareResponse(
        left_report_id=left.id,
        right_report_id=right.id,
        added_keys=added,
        removed_keys=removed,
        changed_keys=changed,
    )


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> ReportOut:
    report = db.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


def _resolve_changes(report: AnalysisReport, product: Product, mapping: dict[str, str] | None = None) -> list[dict]:
    structured = report.structured_json or {}
    mapping = mapping or {}
    changes: list[dict] = []

    for src_key, src_val in structured.items():
        field = mapping.get(src_key, src_key)
        if not hasattr(product, field):
            continue
        old_val = getattr(product, field)
        new_val = src_val
        if isinstance(new_val, (dict, list)):
            new_val = str(new_val)
        old_text = "" if old_val is None else str(old_val)
        new_text = "" if new_val is None else str(new_val)
        if old_text == new_text:
            continue
        changes.append(
            {
                "field_name": field,
                "old_value": old_text,
                "new_value": new_text,
            }
        )
    return changes


@router.post("/{report_id}/apply-preview", response_model=ReportApplyPreviewResponse)
def preview_apply_report(
    report_id: int,
    payload: ReportApplyPreviewRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ReportApplyPreviewResponse:
    report = db.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    product = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    changes = _resolve_changes(report, product, payload.mapping)
    return ReportApplyPreviewResponse(report_id=report.id, product_id=product.id, changes=changes)


@router.post("/{report_id}/apply-confirm", response_model=ReportApplyConfirmResponse)
def apply_report_to_product(
    report_id: int,
    payload: ReportApplyConfirmRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    _: str = Depends(require_roles(["admin", "manager"])),
) -> ReportApplyConfirmResponse:
    report = db.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    product = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    all_changes = _resolve_changes(report, product)
    selected = all_changes
    if payload.fields:
        selected = [item for item in all_changes if item["field_name"] in set(payload.fields)]

    for item in selected:
        db.add(
            ReportApplyChange(
                report_id=report.id,
                product_id=product.id,
                field_name=item["field_name"],
                old_value=item["old_value"],
                new_value=item["new_value"],
                status="applied",
                approved_by=actor,
            )
        )
        setattr(product, item["field_name"], item["new_value"])

    db.add(
        AuditLog(
            actor=actor,
            action="apply_report",
            target_type="product",
            target_id=str(product.id),
            detail_json={"report_id": report.id, "fields": [x["field_name"] for x in selected]},
        )
    )
    db.commit()
    runtime_cache.invalidate_prefix("reports:list:")

    return ReportApplyConfirmResponse(
        report_id=report.id,
        product_id=product.id,
        applied_fields=[x["field_name"] for x in selected],
    )


@router.post("/{report_id}/apply-revert", response_model=ReportApplyConfirmResponse)
def revert_report_apply(
    report_id: int,
    product_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    _: str = Depends(require_roles(["admin", "manager"])),
) -> ReportApplyConfirmResponse:
    report = db.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    product = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    rows = (
        db.query(ReportApplyChange)
        .filter(
            ReportApplyChange.report_id == report_id,
            ReportApplyChange.product_id == product_id,
            ReportApplyChange.status == "applied",
        )
        .order_by(ReportApplyChange.id.desc())
        .all()
    )
    if not rows:
        raise HTTPException(status_code=400, detail="No applied changes to revert")

    reverted_fields: list[str] = []
    for row in rows:
        if hasattr(product, row.field_name):
            setattr(product, row.field_name, row.old_value)
        row.status = "reverted"
        row.approved_by = actor
        row.updated_at = datetime.now(timezone.utc)
        reverted_fields.append(row.field_name)

    db.add(
        AuditLog(
            actor=actor,
            action="revert_report_apply",
            target_type="product",
            target_id=str(product.id),
            detail_json={"report_id": report.id, "fields": reverted_fields},
        )
    )
    db.commit()
    runtime_cache.invalidate_prefix("reports:list:")

    return ReportApplyConfirmResponse(report_id=report.id, product_id=product.id, applied_fields=reverted_fields)
