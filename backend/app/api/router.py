from fastapi import APIRouter

from app.api.routes import auth, competitors, database, health, products

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(competitors.router, prefix="/competitors", tags=["competitors"])
api_router.include_router(database.router, prefix="/database", tags=["database"])
