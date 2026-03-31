from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import SessionLocal, get_db
from app.models.ai_generation import AIGenerationTask
from app.models.product import Product
from app.schemas.ai import (
    AIGenerateRequest,
    AIGenerateResult,
    AIModelListResponse,
    AIModelSelectRequest,
    AITaskApplyResponse,
    AITaskOut,
)
from app.services.ai_service import ai_service

router = APIRouter()


@router.get("/models", response_model=AIModelListResponse)
def list_models(_: str = Depends(get_current_user)) -> AIModelListResponse:
    models = ai_service.list_models()
    selected = ai_service.get_selected_model()
    if not models:
        models = [selected]
    elif selected not in models:
        selected = models[0]
        ai_service.set_selected_model(selected)
    return AIModelListResponse(selected_model=selected, models=models)


@router.put("/models/select", response_model=AIModelListResponse)
def select_model(payload: AIModelSelectRequest, _: str = Depends(get_current_user)) -> AIModelListResponse:
    models = ai_service.list_models()
    if models and payload.model_name not in models:
        raise HTTPException(
            status_code=400,
            detail=f"Model not available: {payload.model_name}. Available: {models}",
        )

    ai_service.set_selected_model(payload.model_name)
    if not models:
        models = [payload.model_name]
    return AIModelListResponse(selected_model=payload.model_name, models=models)


@router.post("/generate-sync", response_model=AIGenerateResult)
def generate_sync(
    payload: AIGenerateRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> AIGenerateResult:
    product = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    model_name = payload.model_name or ai_service.get_selected_model()
    try:
        result = ai_service.generate_sync(
            product=product,
            model_name=model_name,
            language=payload.language,
            length_mode=payload.length_mode,
            target_fields=payload.target_fields,
        )
    except Exception as exc:
        detail = str(exc)
        if "timeout" in detail.lower():
            raise HTTPException(status_code=504, detail=f"模型响应超时（>{settings.ai_task_timeout_seconds}s），请重试或切换模型") from exc
        raise HTTPException(status_code=502, detail=f"模型调用失败: {detail}") from exc
    return AIGenerateResult(**result)


@router.post("/generate-async", response_model=AITaskOut)
def generate_async(
    payload: AIGenerateRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> AITaskOut:
    product = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    model_name = payload.model_name or ai_service.get_selected_model()
    task = ai_service.create_async_task(
        product_id=payload.product_id,
        model_name=model_name,
        language=payload.language,
        length_mode=payload.length_mode,
        target_fields=payload.target_fields,
    )
    return task


@router.get("/tasks/{task_id}", response_model=AITaskOut)
def get_task(task_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> AITaskOut:
    task = db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/tasks/{task_id}/apply", response_model=AITaskApplyResponse)
def apply_task_result(
    task_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> AITaskApplyResponse:
    task = db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != "success" or not task.result_payload:
        raise HTTPException(status_code=400, detail="Task result not ready")

    product = db.query(Product).filter(Product.id == task.product_id, Product.deleted_at.is_(None)).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    updated_fields: list[str] = []
    if "title_zh_opt" in task.result_payload and task.result_payload.get("title_zh_opt"):
        product.title_zh = task.result_payload.get("title_zh_opt")
        updated_fields.append("title_zh")
    if "title_en" in task.result_payload and task.result_payload.get("title_en"):
        product.title_en = task.result_payload.get("title_en")
        updated_fields.append("title_en")
    if "description" in task.result_payload and task.result_payload.get("description"):
        product.description = task.result_payload.get("description")
        updated_fields.append("description")

    db.commit()
    return AITaskApplyResponse(task_id=task.id, product_id=product.id, updated_fields=updated_fields)


@router.websocket("/ws/tasks/{task_id}")
async def ws_task_logs(websocket: WebSocket, task_id: int) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if not payload.get("sub"):
            await websocket.close(code=4401)
            return
    except JWTError:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    sent_count = -1
    last_status = None
    try:
        while True:
            db = SessionLocal()
            try:
                task = db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
                if task is None:
                    await websocket.send_json({"type": "error", "message": "Task not found"})
                    break

                logs = task.stage_logs or []
                if len(logs) != sent_count or task.status != last_status:
                    sent_count = len(logs)
                    last_status = task.status
                    await websocket.send_json(
                        {
                            "type": "update",
                            "task_id": task.id,
                            "status": task.status,
                            "logs": logs,
                            "result": task.result_payload,
                            "error": task.error_message,
                        }
                    )

                if task.status in {"success", "failed"}:
                    break
            finally:
                db.close()

            await asyncio.sleep(settings.ai_async_poll_seconds)
    except WebSocketDisconnect:
        return
    finally:
        await websocket.close()
