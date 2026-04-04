from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ModelSelectionPayload(BaseModel):
    model_name: str = Field(min_length=1, max_length=128)


class LoraTrainTaskCreateRequest(BaseModel):
    profile_name: str = Field(min_length=1, max_length=120)
    base_model: str = Field(min_length=1, max_length=128)
    dataset_name: str = Field(min_length=1, max_length=120)
    epochs: int = Field(default=3, ge=1, le=20)
    batch_size: int = Field(default=4, ge=1, le=64)
    learning_rate: float = Field(default=2e-4, gt=0, le=1)


class LoraTrainTaskOut(BaseModel):
    id: int
    profile_name: str
    base_model: str
    dataset_name: str
    epochs: int
    batch_size: int
    learning_rate: float
    status: str
    progress: int
    queue_mode: str | None
    stage_logs: list[dict[str, Any]] | None
    result_payload: dict[str, Any] | None
    error_message: str | None
    created_by: str
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class LoraModelProfileOut(BaseModel):
    id: int
    profile_name: str
    base_model: str
    dataset_name: str
    status: str
    adapter_path: str | None
    metrics_json: dict[str, Any] | None
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ModelTuningOverviewOut(BaseModel):
    selected_model: str
    models: list[str]
    profiles: list[LoraModelProfileOut]
