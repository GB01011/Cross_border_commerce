from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import SessionLocal, get_db
from app.models.competitor_task import CompetitorTask
from app.models.product import Product
from app.models.system import AgentWorkflowTask
from app.schemas.agent_workflow import AgentWorkflowTaskCreateRequest, AgentWorkflowTaskOut
from app.services.agent_workflow_service import agent_workflow_service

router = APIRouter()


@router.post("/tasks", response_model=AgentWorkflowTaskOut)
def create_task(
    payload: AgentWorkflowTaskCreateRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_current_user),
) -> AgentWorkflowTaskOut:
    task = db.query(CompetitorTask).filter(CompetitorTask.id == payload.competitor_task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Competitor task not found")

    product = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return agent_workflow_service.create_task(
        competitor_task_id=payload.competitor_task_id,
        product_id=payload.product_id,
        model_name=payload.model_name,
        question=payload.question,
        report_title=payload.report_title,
        report_category=payload.report_category,
        actor=actor,
    )


@router.get("/tasks", response_model=list[AgentWorkflowTaskOut])
def list_tasks(
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[AgentWorkflowTaskOut]:
    return db.query(AgentWorkflowTask).order_by(AgentWorkflowTask.id.desc()).limit(100).all()


@router.get("/tasks/{task_id}", response_model=AgentWorkflowTaskOut)
def get_task(task_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> AgentWorkflowTaskOut:
    row = db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return row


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
                task = db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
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
                            "progress": task.progress,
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
