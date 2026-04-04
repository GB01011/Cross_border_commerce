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
    parent_session_id: int | None = None
    context_window: int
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
    template_id: int | None = None
    file_ids: list[int] = Field(default_factory=list)
    file_types: list[str] = Field(default_factory=list)
    quote_message_ids: list[int] = Field(default_factory=list)


class RagContextWindowRequest(BaseModel):
    context_window: int = Field(ge=0, le=30)


class RagBranchRequest(BaseModel):
    source_message_id: int
    title: str | None = Field(default=None, max_length=160)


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
    structured_output: dict | None = None


class RagAskTaskOut(BaseModel):
    id: int
    session_id: int
    question: str
    analysis_mode: str
    status: str
    progress: int
    stage_logs: list[dict] | None = None
    answer: str | None = None
    citations: list[dict] | None = None
    trace_payload: dict | None = None
    error_message: str | None = None
    elapsed_ms: int | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RagMessageOut(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    citations: list[dict] | None = None
    trace_payload: dict | None = None
    structured_output: dict | None = None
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


class AnalysisTemplateBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: Literal["product_insight", "sales_ads", "profit", "compliance", "general"] = "general"
    prompt_prefix: str = Field(min_length=1, max_length=6000)
    output_schema: dict | None = None
    enabled: bool = True


class AnalysisTemplateCreate(AnalysisTemplateBase):
    pass


class AnalysisTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: Literal["product_insight", "sales_ads", "profit", "compliance", "general"] | None = None
    prompt_prefix: str | None = Field(default=None, min_length=1, max_length=6000)
    output_schema: dict | None = None
    enabled: bool | None = None


class AnalysisTemplateOut(BaseModel):
    id: int
    name: str
    category: str
    prompt_prefix: str
    output_schema: dict | None = None
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ComplianceRuleBase(BaseModel):
    platform: str = Field(min_length=1, max_length=40)
    region: str = Field(min_length=1, max_length=20)
    rule_code: str = Field(min_length=1, max_length=80)
    rule_name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=4000)
    keyword_hints: list[str] = Field(default_factory=list)
    enabled: bool = True


class ComplianceRuleCreate(ComplianceRuleBase):
    pass


class ComplianceRuleUpdate(BaseModel):
    platform: str | None = Field(default=None, min_length=1, max_length=40)
    region: str | None = Field(default=None, min_length=1, max_length=20)
    rule_code: str | None = Field(default=None, min_length=1, max_length=80)
    rule_name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, min_length=1, max_length=4000)
    keyword_hints: list[str] | None = None
    enabled: bool | None = None


class ComplianceRuleOut(BaseModel):
    id: int
    platform: str
    region: str
    rule_code: str
    rule_name: str
    description: str
    keyword_hints: list[str] | None = None
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
