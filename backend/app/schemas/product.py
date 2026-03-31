from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

CurrencyType = Literal["CNY", "USD"]
ProductStatusType = Literal["draft", "active", "inactive"]
StatusFilterType = Literal["all", "draft", "active", "inactive"]


class ProductBase(BaseModel):
    sku_code: str = Field(min_length=1, max_length=64)
    title_zh: str = Field(min_length=1, max_length=255)
    title_en: str | None = Field(default=None, max_length=255)
    price: float = Field(default=0, ge=0)
    currency: CurrencyType = "CNY"
    stock: int = Field(default=0, ge=0)
    status: ProductStatusType = "draft"
    main_image_url: str | None = None
    image_urls: list[str] | None = None
    description: str | None = None

    @field_validator("price")
    @classmethod
    def normalize_price(cls, value: float) -> float:
        return round(value, 2)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    sku_code: str | None = Field(default=None, min_length=1, max_length=64)
    title_zh: str | None = Field(default=None, min_length=1, max_length=255)
    title_en: str | None = Field(default=None, max_length=255)
    price: float | None = Field(default=None, ge=0)
    currency: CurrencyType | None = None
    stock: int | None = Field(default=None, ge=0)
    status: ProductStatusType | None = None
    main_image_url: str | None = None
    image_urls: list[str] | None = None
    description: str | None = None

    @field_validator("price")
    @classmethod
    def normalize_price(cls, value: float | None) -> float | None:
        if value is None:
            return value
        return round(value, 2)


class ProductOut(ProductBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductListResponse(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    size: int


class ImportProductsResponse(BaseModel):
    created_count: int
    failed_rows: list[str]
    failed_file_url: str | None = None


class ImportPreviewResponse(BaseModel):
    headers: list[str]
    sample_rows: list[dict]
    suggested_mapping: dict[str, str]


class ImportCommitRequest(BaseModel):
    mapping: dict[str, str]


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


class UploadImageResponse(BaseModel):
    file_url: str
