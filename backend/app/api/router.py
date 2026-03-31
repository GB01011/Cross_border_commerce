from fastapi import APIRouter

from app.api.routes import ai, auth, competitors, database, health, products, rag

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(rag.router, prefix="/rag", tags=["rag"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(competitors.router, prefix="/competitors", tags=["competitors"])
api_router.include_router(database.router, prefix="/database", tags=["database"])
