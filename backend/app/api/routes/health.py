from fastapi import APIRouter

router = APIRouter()


@router.get("/live")
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/ready")
async def readiness() -> dict[str, str]:
    return {"status": "ready", "services": "stub"}


@router.get("/capabilities")
async def capabilities() -> dict:
    return {
        "status": "ok",
        "version": "batch6",
        "features": {
            "reports": True,
            "audit": True,
            "rag_branch": True,
            "rag_context_window": True,
            "auth_users": True,
        },
    }
