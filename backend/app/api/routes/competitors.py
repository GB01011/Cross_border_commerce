from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.competitor_task import CompetitorTask, CompetitorTaskRun
from app.schemas.competitor import (
    CrawledDataListResponse,
    CompetitorTaskCreate,
    CompetitorTaskListResponse,
    CompetitorTaskOut,
    CompetitorTaskRunOut,
    TaskActionResponse,
)
from app.services.competitor_scheduler import competitor_scheduler
from app.services.mongo_store import mongo_store

router = APIRouter()


@router.post("/tasks", response_model=CompetitorTaskOut)
def create_task(
    payload: CompetitorTaskCreate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> CompetitorTaskOut:
    entity = CompetitorTask(
        name=payload.name,
        platform=payload.platform,
        asin_inputs=payload.asin_inputs,
        link_inputs=payload.link_inputs,
        keyword_inputs=payload.keyword_inputs,
        interval_minutes=max(payload.interval_minutes, settings.competitor_min_interval_minutes),
        max_items=min(payload.max_items, settings.competitor_max_items_per_run),
        retry_times=min(payload.retry_times, settings.competitor_max_retries),
        use_playwright=payload.use_playwright,
        crawl_engine=payload.crawl_engine,
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/tasks", response_model=CompetitorTaskListResponse)
def list_tasks(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> CompetitorTaskListResponse:
    items = db.query(CompetitorTask).order_by(CompetitorTask.id.desc()).all()
    return CompetitorTaskListResponse(items=items, total=len(items))


@router.get("/tasks/{task_id}/runs", response_model=list[CompetitorTaskRunOut])
def list_task_runs(
    task_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[CompetitorTaskRunOut]:
    return (
        db.query(CompetitorTaskRun)
        .filter(CompetitorTaskRun.task_id == task_id)
        .order_by(CompetitorTaskRun.id.desc())
        .limit(limit)
        .all()
    )


@router.post("/tasks/{task_id}/run", response_model=TaskActionResponse)
def run_task_once(
    task_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> TaskActionResponse:
    task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    competitor_scheduler.run_once(task_id)
    return TaskActionResponse(task_id=task_id, action="run", status="triggered")


@router.post("/tasks/{task_id}/start", response_model=TaskActionResponse)
def start_task_scheduler(
    task_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> TaskActionResponse:
    task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task.scheduler_enabled = True
    task.is_running = True
    task.status = "running"
    task.stopped_at = None
    task.next_run_at = datetime.now(timezone.utc)
    db.commit()

    competitor_scheduler.start(task_id)
    return TaskActionResponse(task_id=task_id, action="start", status="running")


@router.post("/tasks/{task_id}/stop", response_model=TaskActionResponse)
def stop_task_scheduler(
    task_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> TaskActionResponse:
    task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task.scheduler_enabled = False
    task.is_running = False
    task.status = "stopped"
    task.stopped_at = datetime.now(timezone.utc)
    task.next_run_at = None
    db.commit()

    competitor_scheduler.stop(task_id)
    return TaskActionResponse(task_id=task_id, action="stop", status="stopped")


@router.get("/crawled", response_model=CrawledDataListResponse)
def list_crawled_data(
    task_id: int | None = None,
    scope: str = Query(default="all", pattern="^(all|latest)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    _: str = Depends(get_current_user),
) -> CrawledDataListResponse:
    items, total = mongo_store.list_snapshots(task_id=task_id, scope=scope, page=page, size=size)
    return CrawledDataListResponse(items=items, total=total, page=page, size=size)
