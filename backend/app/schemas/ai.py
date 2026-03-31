from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TargetField = Literal[
    "title_zh_opt",
    "title_en",
    "bullet_points",
    "description",
    "seo_keywords",
]


class AIModelListResponse(BaseModel):
    selected_model: str
    models: list[str]


class AIModelSelectRequest(BaseModel):
    model_name: str = Field(min_length=1, max_length=128)


class AIGenerateRequest(BaseModel):
    product_id: int
    model_name: str | None = None
    language: Literal["zh-en"] = "zh-en"
    length_mode: Literal["short", "standard"] = "standard"
    target_fields: list[TargetField] = Field(default_factory=lambda: [
        "title_zh_opt",
        "title_en",
        "bullet_points",
        "description",
        "seo_keywords",
    ])


class AIGenerateResult(BaseModel):
    title_zh_opt: str | None = None
    title_en: str | None = None
    bullet_points: list[str] | None = None
    description: str | None = None
    seo_keywords: list[str] | None = None


class AITaskOut(BaseModel):
    id: int
    product_id: int
    model_name: str
    language: str
    length_mode: str
    target_fields: list[str]
    status: str
    stage_logs: list[dict] | None = None
    result_payload: dict | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    ended_at: datetime | None = None

    model_config = {"from_attributes": True}


class AITaskApplyResponse(BaseModel):
    task_id: int
    product_id: int
    updated_fields: list[str]


class ImportTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    mapping: dict[str, str]


class ImportTemplateOut(BaseModel):
    id: int
    name: str
    mapping: dict[str, str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
