from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.rag_workspace import RagFile, RagMessage, RagSession
from app.schemas.rag import (
    RagAskRequest,
    RagAskResponse,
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
    )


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
