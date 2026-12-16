r"""
FocusTrack AI Milestone 2 FastAPI Entrypoint.

Run with:
    .\venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000

Swagger UI:
    http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config as root_config
from backend.app.api import analytics, auth, study, translation, users
from backend.app.core.config import ALLOWED_FRONTEND_ORIGINS
from database.db_manager import DatabaseManager
from integration.receiver import BrowserTelemetryReceiver
from integration.sync_manager import SyncManager

try:
    from monitor.activity_tracker import ActivityTracker
except ImportError:  # Windows-only pywin32 monitor is unavailable on Linux hosts
    ActivityTracker = None  # type: ignore[assignment,misc]


def create_app(db_path: str | None = None, start_receiver: bool = True) -> FastAPI:
    """Application factory so tests can inject an isolated temporary SQLite DB."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_path = db_path or root_config.DB_PATH
        db = DatabaseManager(resolved_path)
        tracker = ActivityTracker(db_manager=db) if ActivityTracker is not None else None
        sync_manager = SyncManager()
        receiver = BrowserTelemetryReceiver(db_manager=db, sync_manager=sync_manager)
        if start_receiver:
            receiver.start()

        app.state.db = db
        app.state.tracker = tracker
        app.state.sync_manager = sync_manager
        app.state.receiver = receiver
        try:
            yield
        finally:
            if tracker is not None:
                tracker.stop()
            receiver.stop()

    app = FastAPI(
        title="FocusTrack AI API",
        description=(
            "Milestone 2 REST API for AI-Powered Digital Attention Management, "
            "Study Planning, Focus Mode, and Unified Desktop + Browser Analytics."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(study.router)
    app.include_router(analytics.router)
    app.include_router(translation.router)

    @app.get("/health", tags=["Health"])
    def health_check(request: Request) -> dict[str, object]:
        db: DatabaseManager = request.app.state.db
        tracker = request.app.state.tracker
        sync_manager: SyncManager = request.app.state.sync_manager
        rx = sync_manager.get_status()
        return {
            "status": "ok",
            "service": "FocusTrack AI Milestone 2 Backend",
            "schema_version": db.get_schema_version(),
            "desktop_monitor_status": tracker.status if tracker is not None else "unavailable",
            "browser_receiver_running": rx["receiver_running"],
        }

    # Serve built React + Vite PWA bundle when present (single-service deployment)
    frontend_dist = Path(root_config.BASE_DIR) / "frontend" / "dist"
    if frontend_dist.is_dir():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            api_prefixes = ("auth/", "users/", "study/", "analytics/", "translation/", "health", "docs", "redoc", "openapi.json")
            if full_path in ("auth", "users", "study", "analytics", "translation") or full_path.startswith(api_prefixes):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (frontend_dist / full_path).resolve() if full_path else None
            if (
                candidate is not None
                and candidate.is_file()
                and frontend_dist.resolve() in candidate.parents
            ):
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
