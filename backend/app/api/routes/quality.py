from __future__ import annotations

import math

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.rag_workspace import RagAskTask, RagMessage
from app.models.system import AnalysisReport, QualityReview
from app.schemas.quality import QualityOverviewResponse, QualityReviewCreateRequest, QualityReviewOut

router = APIRouter()


@router.post("/reviews", response_model=QualityReviewOut)
def create_review(
    payload: QualityReviewCreateRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    _: str = Depends(require_roles(["admin", "manager", "analyst"])),
) -> QualityReviewOut:
    report = db.query(AnalysisReport).filter(AnalysisReport.id == payload.report_id).first()
    if not report:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Report not found")

    entity = QualityReview(
        report_id=payload.report_id,
        reviewer=actor,
        accuracy_score=payload.accuracy_score,
        explainability_score=payload.explainability_score,
        comment=payload.comment,
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/reviews", response_model=list[QualityReviewOut])
def list_reviews(db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> list[QualityReviewOut]:
    return db.query(QualityReview).order_by(QualityReview.id.desc()).limit(200).all()


@router.get("/overview", response_model=QualityOverviewResponse)
def quality_overview(db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> QualityOverviewResponse:
    reviews = db.query(QualityReview).all()
    ask_tasks = db.query(RagAskTask).all()
    assistant_msgs = db.query(RagMessage).filter(RagMessage.role == "assistant").all()

    if reviews:
        accuracy_avg = round(sum(item.accuracy_score for item in reviews) / len(reviews), 2)
    else:
        accuracy_avg = 0.0

    if ask_tasks:
        failed = sum(1 for item in ask_tasks if item.status in {"failed", "stopped"})
        fail_rate = round((failed / len(ask_tasks)) * 100, 2)
    else:
        fail_rate = 0.0

    if assistant_msgs:
        cited = sum(1 for item in assistant_msgs if item.citations)
        citation_rate = round((cited / len(assistant_msgs)) * 100, 2)
    else:
        citation_rate = 0.0

    durations = sorted([int(item.duration_ms) for item in assistant_msgs if item.duration_ms and item.duration_ms > 0])
    if durations:
        idx = min(len(durations) - 1, math.ceil(len(durations) * 0.95) - 1)
        p95 = int(durations[idx])
    else:
        p95 = 0

    return QualityOverviewResponse(
        accuracy_avg=accuracy_avg,
        stability_fail_rate=fail_rate,
        explainability_citation_rate=citation_rate,
        performance_p95_ms=p95,
        sample_size=len(assistant_msgs),
    )
