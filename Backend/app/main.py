from contextlib import asynccontextmanager
import logging
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db.init_db import init_db, check_postgis
from app.core.shared_config import get_day0_config
from app.api.auth import router as auth_router
from app.api.complaints import router as complaints_router
from app.api.config import router as config_router
from app.api.incidents import router as incidents_router
from app.api.analyze import router as analyze_router
from app.api.evidence import router as evidence_router
from app.api.analytics import router as analytics_router
from app.api.coins import router as coins_router

logger = logging.getLogger("urbanpulse")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup and shutdown events.
    Initializes DB tables if database is available.
    """
    if settings.ENVIRONMENT != "testing":
        try:
            init_db()
        except Exception as e:
            logger.warning(f"Database auto-init on startup skipped/failed (will retry when DB starts): {e}")
        try:
            from app.services.llm_client import check_ollama_models
            check_ollama_models()
        except Exception as e:
            logger.warning(f"Startup LLM model availability check failed: {e}")
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="UrbanPulse AI Municipal Complaint Analysis & Triage Platform (Track E / Stage E1)",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_max_upload_body_size(request: Request, call_next):
    """
    Allow multi-image multipart requests up to 3x MAX_UPLOAD_SIZE_MB (e.g. 95 MB total),
    while individual files are strictly enforced at MAX_UPLOAD_SIZE_MB (30 MB) per image.
    """
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            max_total_bytes = (settings.MAX_UPLOAD_SIZE_MB * 3 + 5) * 1024 * 1024
            if int(content_length) > max_total_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": f"Request payload exceeds total upload limit (max {settings.MAX_UPLOAD_SIZE_MB} MB per image)."
                    },
                )
        except ValueError:
            pass
    return await call_next(request)

# Register API routers
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/api/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="api_uploads")

app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(complaints_router, prefix=settings.API_V1_STR)
app.include_router(config_router, prefix=settings.API_V1_STR)
app.include_router(incidents_router, prefix=settings.API_V1_STR)
app.include_router(analyze_router, prefix=settings.API_V1_STR)
app.include_router(evidence_router, prefix=settings.API_V1_STR)
app.include_router(analytics_router, prefix=settings.API_V1_STR)
app.include_router(coins_router, prefix=settings.API_V1_STR)


@app.get("/health", tags=["Health & System"])
@app.get("/api/health", tags=["Health & System"])
def health_check():
    """
    System healthcheck verifying API uptime, database connectivity, Track A/B/RAG model status.
    """
    from app.services.ml_severity import get_severity_health_info
    from app.services.llm_client import check_ollama_models

    postgis_status = check_postgis()
    day0 = get_day0_config()
    llm_info = check_ollama_models()
    return {
        "status": "healthy",
        "project": settings.PROJECT_NAME,
        "environment": settings.ENVIRONMENT,
        "database": postgis_status,
        "day0_freeze": day0,
        "classification_model": llm_info["classification_model"],
        "rag_model": llm_info["rag_model"],
        "track_a_llm": llm_info,
        "track_b_severity": get_severity_health_info(),
    }
