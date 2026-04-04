from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import SessionLocal, get_db
from app.models.rag_workspace import AnalysisTemplate, ComplianceRule, RagAskTask, RagFile, RagMessage, RagSession
from app.schemas.rag import (
        RagBranchRequest,
        RagContextWindowRequest,
    AnalysisTemplateCreate,
    AnalysisTemplateOut,
    AnalysisTemplateUpdate,
    ComplianceRuleCreate,
    ComplianceRuleOut,
    ComplianceRuleUpdate,
    RagAskRequest,
    RagAskResponse,
    RagAskTaskOut,
    RagExportResponse,
    RagFileOut,
    RagMessageOut,
    RagModelListResponse,
    ProfitConfigPayload,
    ProfitConfigResponse,
    RagRenameRequest,
    RagSessionCreateRequest,
    RagSessionOut,
    RagStopResponse,
)
from app.services.rag_service import rag_service

router = APIRouter()


@router.get("/models", response_model=RagModelListResponse)
def list_models(_: str = Depends(get_current_user)) -> RagModelListResponse:
    models = rag_service.list_available_models()
    selected = models[0] if models else ""
    return RagModelListResponse(selected_model=selected, models=models)


@router.post("/sessions", response_model=RagSessionOut)
def create_session(
    payload: RagSessionCreateRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagSessionOut:
    try:
        return rag_service.create_session(
            db,
            title=payload.title,
            scope_mode=payload.scope_mode,
            selected_model=payload.selected_model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sessions", response_model=list[RagSessionOut])
def list_sessions(db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> list[RagSessionOut]:
    return db.query(RagSession).order_by(RagSession.last_active_at.desc()).all()


@router.get("/sessions/{session_id}", response_model=RagSessionOut)
def get_session(session_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> RagSessionOut:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/sessions/{session_id}/files", response_model=list[RagFileOut])
async def upload_files(
    session_id: int,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[RagFileOut]:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    results: list[RagFileOut] = []
    for file in files:
        try:
            content = await file.read()
            entity = rag_service.ingest_file(
                db,
                session=session,
                file_name=file.filename or "unknown.txt",
                file_bytes=content,
            )
            results.append(entity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{file.filename}: {exc}") from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"{file.filename}: 文件处理失败: {exc}") from exc

    return results


@router.get("/sessions/{session_id}/files", response_model=list[RagFileOut])
def list_files(session_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> list[RagFileOut]:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return db.query(RagFile).filter(RagFile.session_id == session_id).order_by(RagFile.id.desc()).all()


@router.post("/sessions/{session_id}/ask", response_model=RagAskResponse)
def ask_question(
    session_id: int,
    payload: RagAskRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagAskResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        answer, citations, elapsed, trace_payload = rag_service.answer_question(
            db,
            session=session,
            question=payload.question,
            analysis_mode=payload.analysis_mode,
            template_id=payload.template_id,
            file_ids=payload.file_ids,
            file_types=payload.file_types,
            quote_message_ids=payload.quote_message_ids,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"问答失败: {exc}") from exc

    return RagAskResponse(
        session_id=session.id,
        answer=answer,
        model_name=session.selected_model,
        elapsed_ms=elapsed,
        citations=citations,
        trace_payload=trace_payload,
        structured_output=(trace_payload or {}).get("structured_output") if trace_payload else None,
    )


@router.post("/sessions/{session_id}/ask-async", response_model=RagAskTaskOut)
def ask_question_async(
    session_id: int,
    payload: RagAskRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagAskTaskOut:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    try:
        return rag_service.create_async_ask_task(
            db,
            session=session,
            question=payload.question,
            analysis_mode=payload.analysis_mode,
            template_id=payload.template_id,
            file_ids=payload.file_ids,
            file_types=payload.file_types,
            quote_message_ids=payload.quote_message_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ask-tasks/{task_id}", response_model=RagAskTaskOut)
def get_ask_task(task_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> RagAskTaskOut:
    task = db.query(RagAskTask).filter(RagAskTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/ask-tasks/{task_id}/stop", response_model=RagAskTaskOut)
def stop_ask_task(task_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> RagAskTaskOut:
    task = db.query(RagAskTask).filter(RagAskTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return rag_service.stop_async_ask_task(db, task)


@router.get("/sessions/{session_id}/profit-config", response_model=ProfitConfigResponse)
def get_profit_config(
    session_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProfitConfigResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    cfg = rag_service.get_profit_config(session)
    source = session.profit_config_source or "default"
    return ProfitConfigResponse(session_id=session.id, config=cfg, source=source)


@router.put("/sessions/{session_id}/profit-config", response_model=ProfitConfigResponse)
def save_profit_config(
    session_id: int,
    payload: ProfitConfigPayload,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProfitConfigResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    cfg = rag_service.set_profit_config(
        db,
        session=session,
        config={"field_mapping": payload.field_mapping, "terms": payload.terms},
        source="manual",
    )
    return ProfitConfigResponse(session_id=session.id, config=cfg, source="manual")


@router.post("/sessions/{session_id}/profit-config/upload", response_model=ProfitConfigResponse)
async def upload_profit_config(
    session_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ProfitConfigResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        content = await file.read()
        parsed = rag_service.load_profit_config_from_file(file.filename or "profit_config.json", content)
        cfg = rag_service.set_profit_config(db, session=session, config=parsed, source="upload")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ProfitConfigResponse(session_id=session.id, config=cfg, source="upload")


@router.get("/sessions/{session_id}/messages", response_model=list[RagMessageOut])
def list_messages(
    session_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[RagMessageOut]:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return db.query(RagMessage).filter(RagMessage.session_id == session_id).order_by(RagMessage.id.asc()).all()


@router.put("/sessions/{session_id}/rename", response_model=RagSessionOut)
def rename_session(
    session_id: int,
    payload: RagRenameRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagSessionOut:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session.title = payload.title.strip()
    db.commit()
    db.refresh(session)
    return session


@router.put("/sessions/{session_id}/context-window", response_model=RagSessionOut)
def update_context_window(
    session_id: int,
    payload: RagContextWindowRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagSessionOut:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session.context_window = payload.context_window
    db.commit()
    db.refresh(session)
    return session


@router.post("/sessions/{session_id}/branch", response_model=RagSessionOut)
def branch_session(
    session_id: int,
    payload: RagBranchRequest,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagSessionOut:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    try:
        return rag_service.branch_session(
            db,
            session=session,
            source_message_id=payload.source_message_id,
            title=payload.title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/stop", response_model=RagStopResponse)
def stop_session(
    session_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagStopResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session.status = "stopped"
    db.commit()
    return RagStopResponse(session_id=session.id, status=session.status)


@router.post("/sessions/{session_id}/retry", response_model=RagStopResponse)
def retry_session(
    session_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagStopResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session.status = "active"
    db.commit()
    return RagStopResponse(session_id=session.id, status=session.status)


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> dict:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()
    return {"session_id": session_id, "status": "deleted"}


@router.websocket("/ws/ask-tasks/{task_id}")
async def ws_ask_task_logs(websocket: WebSocket, task_id: int) -> None:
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
                task = db.query(RagAskTask).filter(RagAskTask.id == task_id).first()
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
                            "answer": task.answer,
                            "citations": task.citations,
                            "trace_payload": task.trace_payload,
                            "error": task.error_message,
                            "elapsed_ms": task.elapsed_ms,
                        }
                    )

                if task.status in {"success", "failed", "stopped"}:
                    break
            finally:
                db.close()

            await asyncio.sleep(settings.ai_async_poll_seconds)
    except WebSocketDisconnect:
        return
    finally:
        await websocket.close()


@router.get("/templates", response_model=list[AnalysisTemplateOut])
def list_templates(
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[AnalysisTemplateOut]:
    return rag_service.list_templates(db, category=category)


@router.post("/templates", response_model=AnalysisTemplateOut)
def create_template(
    payload: AnalysisTemplateCreate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> AnalysisTemplateOut:
    existed = db.query(AnalysisTemplate).filter(AnalysisTemplate.name == payload.name.strip()).first()
    if existed:
        raise HTTPException(status_code=400, detail="模板名称已存在")
    return rag_service.create_template(db, payload.model_dump())


@router.put("/templates/{template_id}", response_model=AnalysisTemplateOut)
def update_template(
    template_id: int,
    payload: AnalysisTemplateUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> AnalysisTemplateOut:
    entity = db.query(AnalysisTemplate).filter(AnalysisTemplate.id == template_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Template not found")
    return rag_service.update_template(db, entity, payload.model_dump(exclude_unset=True))


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> dict:
    entity = db.query(AnalysisTemplate).filter(AnalysisTemplate.id == template_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Template not found")
    db.delete(entity)
    db.commit()
    return {"id": template_id, "status": "deleted"}


@router.get("/compliance-rules", response_model=list[ComplianceRuleOut])
def list_compliance_rules(
    platform: str | None = Query(default=None),
    region: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> list[ComplianceRuleOut]:
    return rag_service.list_compliance_rules(db, platform=platform, region=region)


@router.post("/compliance-rules", response_model=ComplianceRuleOut)
def create_compliance_rule(
    payload: ComplianceRuleCreate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ComplianceRuleOut:
    return rag_service.create_compliance_rule(db, payload.model_dump())


@router.put("/compliance-rules/{rule_id}", response_model=ComplianceRuleOut)
def update_compliance_rule(
    rule_id: int,
    payload: ComplianceRuleUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> ComplianceRuleOut:
    entity = db.query(ComplianceRule).filter(ComplianceRule.id == rule_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rag_service.update_compliance_rule(db, entity, payload.model_dump(exclude_unset=True))


@router.delete("/compliance-rules/{rule_id}")
def delete_compliance_rule(rule_id: int, db: Session = Depends(get_db), _: str = Depends(get_current_user)) -> dict:
    entity = db.query(ComplianceRule).filter(ComplianceRule.id == rule_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(entity)
    db.commit()
    return {"id": rule_id, "status": "deleted"}


@router.post("/sessions/{session_id}/export", response_model=RagExportResponse)
def export_report(
    session_id: int,
    export_format: str = Query(default="excel", pattern="^(excel|word)$"),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
) -> RagExportResponse:
    session = db.query(RagSession).filter(RagSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        url = rag_service.export_report(db, session=session, export_format=export_format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return RagExportResponse(file_url=url, format=export_format)
