import os
from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from backend.llm.config import ConfigurationError
from backend.llm.adapters import LLMError
from .security import require_auth
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from .routers import auth, modules, sessions, reports, health, voice, model_config


def create_app() -> FastAPI:
    api_app = FastAPI(title="Structured Clinical Interview and Assessment Interview API", version="0.1.0")

    frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    api_app.add_middleware(
        CORSMiddleware,
        allow_origins=[frontend_origin] if frontend_origin != "*" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    api_app.include_router(health.router, prefix="")
    api_app.include_router(auth.router, prefix="/auth", tags=["auth"])
    api_app.include_router(model_config.router, prefix="/model-config", tags=["configuration"], dependencies=[Depends(require_auth)])
    api_app.include_router(modules.router, prefix="/modules", tags=["modules"], dependencies=[Depends(require_auth)])
    api_app.include_router(sessions.router, prefix="/sessions", tags=["sessions"], dependencies=[Depends(require_auth)])
    api_app.include_router(reports.router, prefix="/sessions", tags=["reports"], dependencies=[Depends(require_auth)])
    api_app.include_router(voice.router, prefix="/api", tags=["voice"], dependencies=[Depends(require_auth)])  # exposes /api/voice/*
    # Serve built frontend (Vite) in production if available
    project_root = Path(__file__).resolve().parents[2]
    dist_dir = project_root / "frontend" / "dist"
    index_file = dist_dir / "index.html"

    if dist_dir.exists() and index_file.exists():
        # Serve static assets (e.g., /assets/*)
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            api_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        # Serve index.html at root
        @api_app.get("/", include_in_schema=False)
        def serve_index_root():
            return FileResponse(str(index_file))

        # SPA/static fallback: if a file exists under dist, serve it; otherwise serve index.html
        @api_app.get("/{full_path:path}", include_in_schema=False)
        def serve_index_spa(full_path: str):
            candidate = (dist_dir / full_path.lstrip("/")) if full_path else index_file
            candidate_resolved = candidate.resolve()
            if candidate_resolved.is_file() and candidate_resolved.is_relative_to(dist_dir.resolve()):
                return FileResponse(str(candidate_resolved))
            return FileResponse(str(index_file))

    @api_app.exception_handler(ConfigurationError)
    async def configuration_error(request: Request, exc: ConfigurationError):
        return JSONResponse(status_code=400, content={"detail": str(exc), "agent": exc.agent})

    @api_app.exception_handler(LLMError)
    async def inference_error(request: Request, exc: LLMError):
        return JSONResponse(status_code=502, content={
            "detail": str(exc), "agent": exc.agent, "providerStatus": exc.http_status,
        })

    @api_app.exception_handler(RequestValidationError)
    async def request_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": "Invalid request fields or values"})

    @api_app.exception_handler(KeyError)
    async def missing_session(request: Request, exc: KeyError):
        return JSONResponse(status_code=404, content={"detail": "Session or resource not found"})

    return api_app


app = create_app()



