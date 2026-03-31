from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RagModelListResponse(BaseModel):
    selected_model: str
    models: list[str]


class RagSessionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    scope_mode: Literal["files_only", "hybrid"] = "files_only"
    selected_model: str = Field(min_length=1, max_length=128)


class RagSessionOut(BaseModel):
    id: int
    title: str
    scope_mode: str
    selected_model: str
    status: str
    total_files: int
    profit_config_json: dict | None = None
    profit_config_source: str | None = None
    created_at: datetime
    updated_at: datetime
    last_active_at: datetime

    model_config = {"from_attributes": True}


class RagFileOut(BaseModel):
    id: int
    session_id: int
    filename: str
    file_type: str
    file_size: int
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class RagAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    analysis_mode: Literal["general", "product_insight", "sales_ads", "profit", "compliance"] = "general"


class RagCitation(BaseModel):
    file_id: int | None = None
    file_name: str
    chunk_index: int | None = None
    score: float | None = None
    excerpt: str


class RagAskResponse(BaseModel):
    session_id: int
    answer: str
    model_name: str
    elapsed_ms: int
    citations: list[RagCitation]
    trace_payload: dict | None = None


class RagMessageOut(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    citations: list[dict] | None = None
    trace_payload: dict | None = None
    model_name: str | None = None
    duration_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RagRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)


class RagExportResponse(BaseModel):
    file_url: str
    format: Literal["excel", "word"]


class RagStopResponse(BaseModel):
    session_id: int
    status: str


class ProfitConfigPayload(BaseModel):
    field_mapping: dict[str, str] = Field(default_factory=dict)
    terms: dict[str, float] = Field(default_factory=dict)


class ProfitConfigResponse(BaseModel):
    session_id: int
    config: dict
    source: str
