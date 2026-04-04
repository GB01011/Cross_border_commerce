from datetime import datetime

from pydantic import BaseModel, Field


class QualityReviewCreateRequest(BaseModel):
    report_id: int
    accuracy_score: int = Field(ge=1, le=5)
    explainability_score: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class QualityReviewOut(BaseModel):
    id: int
    report_id: int
    reviewer: str
    accuracy_score: int
    explainability_score: int
    comment: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class QualityOverviewResponse(BaseModel):
    accuracy_avg: float
    stability_fail_rate: float
    explainability_citation_rate: float
    performance_p95_ms: int
    sample_size: int
