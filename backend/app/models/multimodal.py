from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base


class ProductImageEmbedding(Base):
    __tablename__ = "product_image_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), unique=True, index=True)
    image_url: Mapped[str] = mapped_column(String(1024))
    model_name: Mapped[str] = mapped_column(String(120), default="ViT-B-32")
    pretrained_name: Mapped[str] = mapped_column(String(120), default="laion2b_s34b_b79k")
    embedding: Mapped[list[float]] = mapped_column(JSON)
    vector_norm: Mapped[float] = mapped_column(Float)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
