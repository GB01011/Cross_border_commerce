from datetime import datetime

from pydantic import BaseModel, Field


class ReportCreateFromMessageRequest(BaseModel):
    message_id: int
    title: str | None = Field(default=None, max_length=200)
    category: str = Field(default="general", max_length=40)


class ReportOut(BaseModel):
    id: int
    session_id: int | None
    source_message_id: int
    title: str
    category: str
    summary: str
    structured_json: dict | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ReportApplyPreviewRequest(BaseModel):
    product_id: int
    mapping: dict[str, str] = Field(default_factory=dict)


class ReportApplyChangeItem(BaseModel):
    field_name: str
    old_value: str | None = None
    new_value: str | None = None


class ReportApplyPreviewResponse(BaseModel):
    report_id: int
    product_id: int
    changes: list[ReportApplyChangeItem]


class ReportApplyConfirmRequest(BaseModel):
    product_id: int
    fields: list[str] = Field(default_factory=list)


class ReportApplyConfirmResponse(BaseModel):
    report_id: int
    product_id: int
    applied_fields: list[str]


class ReportCompareResponse(BaseModel):
    left_report_id: int
    right_report_id: int
    added_keys: list[str]
    removed_keys: list[str]
    changed_keys: list[str]
