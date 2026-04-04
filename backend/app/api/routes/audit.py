from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.system import AuditLog
from app.schemas.audit import AuditLogOut

router = APIRouter()


@router.get("/logs", response_model=list[AuditLogOut])
def list_audit_logs(
    actor: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: str = Depends(get_current_user),
    __: str = Depends(require_roles(["admin", "manager"])),
) -> list[AuditLogOut]:
    query = db.query(AuditLog)
    if actor:
        query = query.filter(AuditLog.actor == actor)
    if action:
        query = query.filter(AuditLog.action == action)
    return query.order_by(AuditLog.id.desc()).limit(limit).all()
