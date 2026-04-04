from datetime import datetime

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: int
    actor: str
    action: str
    target_type: str
    target_id: str
    detail_json: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
