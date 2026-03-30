from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.models.competitor_task import CompetitorTask, CompetitorTaskRun, DataAsset
from app.models.product import Product


def _run_lightweight_migrations() -> None:
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        rows = conn.execute(text("PRAGMA table_info(competitor_tasks)")).fetchall()
        cols = {row[1] for row in rows}
        if "use_playwright" not in cols:
            conn.execute(
                text("ALTER TABLE competitor_tasks ADD COLUMN use_playwright BOOLEAN DEFAULT 0")
            )


def create_app() -> FastAPI:
    _ = Product
    _ = CompetitorTask
    _ = CompetitorTaskRun
    _ = DataAsset
    Base.metadata.create_all(bind=engine)
    _run_lightweight_migrations()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs",
        redoc_url=f"{settings.api_v1_prefix}/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    media_root = Path(settings.media_root).resolve()
    media_root.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=str(media_root)), name="media")

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["system"])
    async def root() -> dict[str, str]:
        return {"message": "CrossBorder backend is running"}

    return app


app = create_app()
