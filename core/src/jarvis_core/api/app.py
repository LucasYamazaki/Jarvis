from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Settings, get_settings
from ..db import Database
from ..models import Setting
from ..orchestrator import Orchestrator
from ..providers import LLMProvider, build_provider, close, warm
from ..tools import ToolContext
from .memory_routes import router as memory_router
from .routes import PROVIDERS, router
from .tool_routes import router as tool_router

log = logging.getLogger(__name__)


def _find_web_dist(settings: Settings) -> Path | None:
    if settings.web_dist:
        return settings.web_dist if settings.web_dist.exists() else None
    candidate = Path(__file__).resolve().parents[4] / "web" / "dist"
    return candidate if candidate.exists() else None


def create_app(
    settings: Settings | None = None,
    db: Database | None = None,
    provider: LLMProvider | None = None,
    tool_ctx: ToolContext | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    db = db or Database(f"sqlite:///{settings.db_path}")
    db.migrate()

    if provider is None:
        name = settings.provider
        with db.sessionmaker() as s:
            row = s.get(Setting, "provider")
            if row and row.value in PROVIDERS:
                name = row.value
        provider = build_provider(settings, name)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await warm(app.state.orchestrator.provider)
        yield
        await close(app.state.orchestrator.provider)

    app = FastAPI(title="Jarvis", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db
    app.state.orchestrator = Orchestrator(settings, provider, tool_ctx=tool_ctx)
    if tool_ctx is None:
        from ..spotify_client import SpotifyClient

        app.state.orchestrator.tool_ctx.spotify = SpotifyClient(settings.spotify_device)
        for d in app.state.orchestrator.tool_ctx.allowed_dirs:
            d.mkdir(parents=True, exist_ok=True)  # pasta do Jarvis pronta para notas
    app.include_router(router)
    app.include_router(memory_router)
    app.include_router(tool_router)

    if settings.dev_cors_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[settings.dev_cors_origin],
            allow_methods=["*"],
            allow_headers=["*"],
        )

    dist = _find_web_dist(settings)
    if dist:
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            f = (dist / path).resolve()
            if path and f.is_file() and dist.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    log.info("Jarvis %s pronto. Provedor: %s", __version__, provider.name)
    return app
