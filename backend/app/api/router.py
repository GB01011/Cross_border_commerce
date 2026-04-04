from fastapi import APIRouter

from app.api.routes import (
	agent_workflow,
	ai,
	audit,
	auth,
	competitors,
	database,
	health,
	model_tuning,
	multimodal,
	products,
	quality,
	rag,
	reports,
)

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(rag.router, prefix="/rag", tags=["rag"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(competitors.router, prefix="/competitors", tags=["competitors"])
api_router.include_router(database.router, prefix="/database", tags=["database"])
api_router.include_router(multimodal.router, prefix="/multimodal", tags=["multimodal"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(quality.router, prefix="/quality", tags=["quality"])
api_router.include_router(audit.router, prefix="/audit", tags=["audit"])
api_router.include_router(agent_workflow.router, prefix="/agent-workflow", tags=["agent-workflow"])
api_router.include_router(model_tuning.router, prefix="/model-tuning", tags=["model-tuning"])
