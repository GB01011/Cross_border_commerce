from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.system import LoraModelProfile, LoraTrainTask
from app.schemas.model_tuning import (
    LoraModelProfileOut,
    LoraTrainTaskCreateRequest,
    LoraTrainTaskOut,
    ModelSelectionPayload,
    ModelTuningOverviewOut,
)
from app.services.ai_service import ai_service
from app.services.lora_service import lora_service

router = APIRouter()


@router.get("/overview", response_model=ModelTuningOverviewOut)
def model_overview(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ModelTuningOverviewOut:
    models = ai_service.list_models()
    selected = ai_service.get_selected_model()
    if not models:
        models = [selected]
    profiles = db.query(LoraModelProfile).order_by(LoraModelProfile.id.desc()).limit(100).all()
    return ModelTuningOverviewOut(selected_model=selected, models=models, profiles=profiles)


@router.put("/models/select", response_model=ModelTuningOverviewOut)
def select_model(
    payload: ModelSelectionPayload,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
    __: str = Depends(require_roles(["admin", "manager"])),
) -> ModelTuningOverviewOut:
    models = ai_service.list_models()
    if models and payload.model_name not in models:
        raise HTTPException(status_code=400, detail=f"Model not available: {payload.model_name}")

    ai_service.set_selected_model(payload.model_name)
    profiles = db.query(LoraModelProfile).order_by(LoraModelProfile.id.desc()).limit(100).all()
    if not models:
        models = [payload.model_name]
    return ModelTuningOverviewOut(selected_model=payload.model_name, models=models, profiles=profiles)


@router.get("/profiles", response_model=list[LoraModelProfileOut])
def list_profiles(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[LoraModelProfileOut]:
    return db.query(LoraModelProfile).order_by(LoraModelProfile.id.desc()).limit(200).all()


@router.post("/train-tasks", response_model=LoraTrainTaskOut)
def create_train_task(
    payload: LoraTrainTaskCreateRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
    _: str = Depends(require_roles(["admin", "manager"])),
) -> LoraTrainTaskOut:
    existed = db.query(LoraTrainTask).filter(
        LoraTrainTask.status.in_(["queued", "running"]),
        LoraTrainTask.profile_name == payload.profile_name,
    ).first()
    if existed:
        raise HTTPException(status_code=409, detail="同名训练任务正在执行，请稍后重试")

    task = lora_service.create_train_task(
        profile_name=payload.profile_name,
        base_model=payload.base_model,
        dataset_name=payload.dataset_name,
        epochs=payload.epochs,
        batch_size=payload.batch_size,
        learning_rate=payload.learning_rate,
        actor=actor,
    )
    return task


@router.get("/train-tasks", response_model=list[LoraTrainTaskOut])
def list_train_tasks(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[LoraTrainTaskOut]:
    return db.query(LoraTrainTask).order_by(LoraTrainTask.id.desc()).limit(200).all()


@router.get("/train-tasks/{task_id}", response_model=LoraTrainTaskOut)
def get_train_task(
    task_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> LoraTrainTaskOut:
    task = db.query(LoraTrainTask).filter(LoraTrainTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task
