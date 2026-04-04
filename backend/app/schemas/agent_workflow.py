from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AgentWorkflowTaskCreateRequest(BaseModel):
    competitor_task_id: int = Field(ge=1)
    product_id: int = Field(ge=1)
    model_name: str | None = None
    question: str | None = None
    report_title: str | None = None
    report_category: str = "product_insight"


class AgentWorkflowTaskOut(BaseModel):
    id: int
    competitor_task_id: int
    product_id: int
    model_name: str
    question: str | None
    status: str
    progress: int
    stage_logs: list[dict] | None
    result_payload: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None

    model_config = {"from_attributes": True}
