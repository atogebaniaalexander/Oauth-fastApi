from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.core.config import settings


app = FastAPI(title=settings.app_name, version=settings.app_version)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_router)
