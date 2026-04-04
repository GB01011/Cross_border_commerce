from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PlatformType = Literal["amazon"]


class CompetitorTaskBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    platform: PlatformType = "amazon"
    asin_inputs: list[str] = Field(default_factory=list)
    link_inputs: list[str] = Field(default_factory=list)
    keyword_inputs: list[str] = Field(default_factory=list)
    interval_minutes: int = Field(default=10, ge=10)
    max_items: int = Field(default=50, ge=1, le=50)
    retry_times: int = Field(default=2, ge=0, le=2)
    use_playwright: bool = False
    crawl_engine: Literal["scrapy", "adapter"] = "scrapy"

    @field_validator("asin_inputs", "link_inputs", "keyword_inputs")
    @classmethod
    def sanitize_inputs(cls, values: list[str]) -> list[str]:
        return [v.strip() for v in values if str(v).strip()]


class CompetitorTaskCreate(CompetitorTaskBase):
    pass


class CompetitorTaskOut(CompetitorTaskBase):
    id: int
    is_running: bool
    scheduler_enabled: bool
    status: str
    last_run_at: datetime | None
    next_run_at: datetime | None
    stopped_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CompetitorTaskRunOut(BaseModel):
    id: int
    task_id: int
    status: str
    total_count: int
    success_count: int
    failed_count: int
    message: str | None
    input_snapshot: dict | None
    started_at: datetime
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class TaskActionResponse(BaseModel):
    task_id: int
    action: str
    status: str


class CompetitorTaskListResponse(BaseModel):
    items: list[CompetitorTaskOut]
    total: int


class CrawledDataItem(BaseModel):
    snapshot_id: str
    task_id: int
    run_id: int
    platform: str
    captured_at: datetime
    asin: str | None
    title: str | None
    price: float | None
    rating: float | None
    review_count: int | None
    main_image: str | None
    category: str | None
    source_url: str | None


class CrawledDataListResponse(BaseModel):
    items: list[CrawledDataItem]
    total: int
    page: int
    size: int


class DataAssetOut(BaseModel):
    id: int
    category: str
    file_name: str
    file_url: str
    file_type: str | None
    file_size: int
    note: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DataAssetListResponse(BaseModel):
    items: list[DataAssetOut]
    total: int
    page: int
    size: int


class ImportPreviewResponse(BaseModel):
    headers: list[str]
    sample_rows: list[dict]
    suggested_mapping: dict[str, str]
