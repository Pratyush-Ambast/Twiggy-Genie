"""Main FastAPI application for Twiggy Commerce API + Genie Agent + Mounted Remote MCP Server (/mcp)."""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

REPO_ROOT = Path(__file__).resolve().parents[3]
MCP_DIR = REPO_ROOT / "services" / "mcp-server"
for p in (str(REPO_ROOT), str(MCP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from .api import agent as agent_router  # noqa: E402
from .api import auth as auth_router  # noqa: E402
from .api import cart as cart_router  # noqa: E402
from .api import extras as extras_router  # noqa: E402
from .api import orders as orders_router  # noqa: E402
from .api import restaurants as restaurants_router  # noqa: E402
from .core.config import get_settings  # noqa: E402
from .core.database import SessionLocal, init_db  # noqa: E402
from .core.errors import DomainError  # noqa: E402
from .models.entities import Dish, Restaurant  # noqa: E402

try:
    from server import get_mcp_tool_names, mcp_asgi_app, mcp_session_manager  # noqa: E402
    _MCP_AVAILABLE = True
except Exception as _mcp_exc:
    import logging
    logging.getLogger(__name__).warning("MCP server mount failed: %s", _mcp_exc)
    mcp_asgi_app = None
    mcp_session_manager = None
    _MCP_AVAILABLE = False


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Auto-seed local DB only if empty (never destructive!)
    db = SessionLocal()
    try:
        if db.query(Restaurant).count() == 0:
            import_script_dir = REPO_ROOT / "data" / "import-scripts"
            if str(import_script_dir) not in sys.path:
                sys.path.insert(0, str(import_script_dir))
            from import_dataset import import_all
            import_all(db)
    finally:
        db.close()

    if _MCP_AVAILABLE and mcp_session_manager is not None:
        async with mcp_session_manager.run():
            yield
    else:
        yield


settings = get_settings()
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="AI-Powered Food Commerce API, Remote MCP Server (/mcp), and Genie Agent Backend.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"error": "VALIDATION_ERROR", "message": str(exc)})


@app.get("/health", tags=["Health"])
def health() -> dict:
    db = SessionLocal()
    try:
        r_count = db.query(Restaurant).count()
        d_count = db.query(Dish).count()
    finally:
        db.close()
    return {
        "status": "ok",
        "service": "twiggy-commerce-api",
        "database_mode": "postgresql" if settings.is_postgres else "sqlite_fallback",
        "restaurants_count": r_count,
        "dishes_count": d_count,
        "ai_provider": settings.effective_ai_provider,
        "mcp_mounted": _MCP_AVAILABLE,
        "mcp_endpoint": "/mcp" if _MCP_AVAILABLE else None,
        "mcp_tools": get_mcp_tool_names() if _MCP_AVAILABLE else [],
    }


@app.get("/", tags=["Health"])
def root() -> dict:
    return {
        "name": "Twiggy + Genie",
        "docs": "/docs",
        "health": "/health",
        "mcp_endpoint": "/mcp",
        "eval_token_endpoint": "POST /api/eval/token",
    }


app.include_router(auth_router.router)
app.include_router(restaurants_router.router)
app.include_router(cart_router.router)
app.include_router(orders_router.router)
app.include_router(extras_router.router)
app.include_router(agent_router.router)

if _MCP_AVAILABLE and mcp_asgi_app is not None:
    class _MCPTrailingSlashRewrite:
        """Rewrite exact /mcp -> /mcp/ so Streamable HTTP POST works without 307 redirect."""
        def __init__(self, inner):
            self.inner = inner

        async def __call__(self, scope, receive, send):
            if scope["type"] == "http" and scope.get("path") == "/mcp":
                scope = dict(scope)
                scope["path"] = "/mcp/"
            await self.inner(scope, receive, send)

    app.add_middleware(_MCPTrailingSlashRewrite)
    app.mount("/mcp", mcp_asgi_app)
