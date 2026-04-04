from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import settings
from app.core.rate_limit import RateLimitMiddleware
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.ai_generation import AIGenerationTask, AIModelConfig, ImportMappingTemplate
from app.models.competitor_task import CompetitorTask, CompetitorTaskRun, DataAsset
from app.models.multimodal import ProductImageEmbedding
from app.models.product import Product
from app.models.rag_workspace import (
    AnalysisTemplate,
    ComplianceRule,
    RagEmbeddingCache,
    RagAskTask,
    RagChunk,
    RagFile,
    RagMessage,
    RagSession,
)
from app.models.system import (
    AgentWorkflowTask,
    AnalysisReport,
    AuditLog,
    LoraModelProfile,
    LoraTrainTask,
    QualityReview,
    ReportApplyChange,
    UserAccount,
)
from app.services.password import hash_password
from app.services.rag_service import rag_service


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
        if "crawl_engine" not in cols:
            conn.execute(
                text("ALTER TABLE competitor_tasks ADD COLUMN crawl_engine VARCHAR(24) DEFAULT 'scrapy'")
            )

        rag_session_rows = conn.execute(text("PRAGMA table_info(rag_sessions)")).fetchall()
        rag_session_cols = {row[1] for row in rag_session_rows}
        if rag_session_rows and "profit_config_json" not in rag_session_cols:
            conn.execute(text("ALTER TABLE rag_sessions ADD COLUMN profit_config_json JSON"))
        if rag_session_rows and "profit_config_source" not in rag_session_cols:
            conn.execute(text("ALTER TABLE rag_sessions ADD COLUMN profit_config_source VARCHAR(32)"))
        if rag_session_rows and "parent_session_id" not in rag_session_cols:
            conn.execute(text("ALTER TABLE rag_sessions ADD COLUMN parent_session_id INTEGER"))
        if rag_session_rows and "context_window" not in rag_session_cols:
            conn.execute(text("ALTER TABLE rag_sessions ADD COLUMN context_window INTEGER DEFAULT 8"))

        rag_message_rows = conn.execute(text("PRAGMA table_info(rag_messages)")).fetchall()
        rag_message_cols = {row[1] for row in rag_message_rows}
        if rag_message_rows and "trace_payload" not in rag_message_cols:
            conn.execute(text("ALTER TABLE rag_messages ADD COLUMN trace_payload JSON"))
        if rag_message_rows and "structured_output" not in rag_message_cols:
            conn.execute(text("ALTER TABLE rag_messages ADD COLUMN structured_output JSON"))


def create_app() -> FastAPI:
    _ = Product
    _ = CompetitorTask
    _ = CompetitorTaskRun
    _ = DataAsset
    _ = ProductImageEmbedding
    _ = AIModelConfig
    _ = AIGenerationTask
    _ = ImportMappingTemplate
    _ = RagSession
    _ = RagFile
    _ = RagChunk
    _ = RagMessage
    _ = RagAskTask
    _ = AnalysisTemplate
    _ = ComplianceRule
    _ = RagEmbeddingCache
    _ = UserAccount
    _ = AuditLog
    _ = AnalysisReport
    _ = ReportApplyChange
    _ = QualityReview
    _ = AgentWorkflowTask
    _ = LoraModelProfile
    _ = LoraTrainTask
    Base.metadata.create_all(bind=engine)
    _run_lightweight_migrations()

    db = SessionLocal()
    try:
        rag_service.ensure_phase5_defaults(db)
        existed = db.query(UserAccount).filter(UserAccount.username == settings.admin_username).first()
        if not existed:
            db.add(
                UserAccount(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                    enabled=1,
                )
            )
            db.commit()
    finally:
        db.close()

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
    app.add_middleware(RateLimitMiddleware)

    media_root = Path(settings.media_root).resolve()
    media_root.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=str(media_root)), name="media")

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["system"])
    async def root() -> dict[str, str]:
        return {"message": "CrossBorder backend is running"}

    return app


app = create_app()
