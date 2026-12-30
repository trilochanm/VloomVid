from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.api.admin_billing_routes import router as admin_billing_router
from backend.api.admin_model_routes import router as admin_model_router
from backend.api.admin_routes import router as admin_router
from backend.api.audio_routes import router as audio_router
from backend.api.auth_routes import router as auth_router
from backend.api.avatar_routes import router as avatar_router
from backend.api.billing_routes import router as billing_router
from backend.api.image_routes import router as image_router
from backend.api.routes import router
from backend.api.subscription_routes import router as subscription_router
from backend.api.credit_routes import router as credit_router
from backend.api.plan_routes import router as plan_router
from backend.api.tools_routes import router as tools_router
from backend.api.user_routes import router as user_router
from backend.config import settings
from backend.database.connection import SessionLocal


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(
    title="AI Video Generator API",
    description="Production API for AI video generation.",
    version="1.0.0",
    lifespan=lifespan,
)


def _database_is_ready() -> bool:
    db = None
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        if db is not None:
            db.close()


@app.get("/api/v1/health")
def health_check():
    database_ready = _database_is_ready()
    payload = {
        "status": "ok" if database_ready else "error",
        "service": "ai-video-generator",
        "db": "ready" if database_ready else "unavailable",
    }
    return JSONResponse(
        content=payload,
        status_code=200 if database_ready else 503,
    )


@app.get("/api/v1/health/live")
def liveness_check():
    return {
        "status": "ok",
        "service": "ai-video-generator",
    }


@app.get("/api/v1/health/ready")
def readiness_check():
    database_ready = _database_is_ready()
    payload = (
        {
            "status": "ok",
            "service": "ai-video-generator",
            "database": "ready",
        }
        if database_ready
        else {
            "status": "error",
            "service": "ai-video-generator",
            "database": "unavailable",
        }
    )
    return JSONResponse(
        content=payload,
        status_code=200 if database_ready else 503,
    )


app.include_router(router)
app.include_router(image_router)
app.include_router(audio_router)
app.include_router(avatar_router)
app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(subscription_router)
app.include_router(credit_router)
app.include_router(plan_router)
app.include_router(tools_router)
app.include_router(user_router)
app.include_router(admin_router)
app.include_router(admin_model_router)
app.include_router(admin_billing_router)
