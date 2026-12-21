"""

AI Site Studio — FastAPI Application Entry Point (Active: Gemini 3.5 Models)

This module creates and configures the FastAPI application with:
- CORS middleware
- Global exception handlers
- API v1 router registration
- Health check endpoint
- Lifespan context (DB + Redis startup/shutdown)

"""

import os

import sys

if sys.platform == "win32":

    try:

        sys.stdout.reconfigure(encoding="utf-8")

        sys.stderr.reconfigure(encoding="utf-8")

    except Exception:

        pass

import logging
import asyncio
import uuid
import re
import time

logger = logging.getLogger("app.main")

from contextlib import asynccontextmanager

from typing import AsyncGenerator



from fastapi import FastAPI, Request, Response, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.middleware.cors import CORSMiddleware

from fastapi.middleware.trustedhost import TrustedHostMiddleware

from fastapi.responses import JSONResponse, PlainTextResponse

from fastapi.exceptions import RequestValidationError

from sqlalchemy import select



from app.core.config import settings

from app.core.database import AsyncSessionLocal, init_db, get_db

from app.core.redis import get_redis_client
from app.core.logging_filter import PIIRedactionFilter
from app.core.persistent_logging import configure_terminal_logging

# Attach PII redaction filter & timestamps to terminal/root logging (F-28)
_root_logger = logging.getLogger()
_root_logger.addFilter(PIIRedactionFilter())
for _handler in _root_logger.handlers:
    _handler.addFilter(PIIRedactionFilter())
configure_terminal_logging()

from app.api.v1.router import api_router

from app.models.deployment import Deployment, Domain





@asynccontextmanager

async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:

    """Application lifespan: startup → yield → shutdown."""

    # Startup
    from app.core.persistent_logging import configure_persistent_logging
    configure_persistent_logging()

    try:
        await init_db()
        from app.core.commerce_database import commerce_engine, init_commerce_db
        await init_commerce_db()
    except Exception:
        logger.exception("Database initialization failed during startup")
        raise

    try:

        from app.core.redis import check_redis_health

        health_info = await check_redis_health()

        if health_info.get("status") == "connected":

            app.state.redis = await get_redis_client()

            print(f"[REDIS OK] Site Studio API started | Redis connected ({health_info.get('latency_ms')}ms) | env={settings.ENVIRONMENT}")

        elif health_info.get("status") == "unconfigured":

            app.state.redis = None

            print(f"[REDIS INFO] Site Studio API started | Redis unconfigured (L1 memory cache active) | env={settings.ENVIRONMENT}")

        else:

            app.state.redis = None

            print(f"[REDIS WARN] Site Studio API started | Redis unreachable: {health_info.get('error')} | env={settings.ENVIRONMENT}")

    except Exception as e_redis:

        app.state.redis = None

        print(f"[REDIS WARN] Site Studio API started | Redis check error: {e_redis} | env={settings.ENVIRONMENT}")

    # Reap expired demo containers without interrupting sessions owned by other workers.
    if os.environ.get("DOCKER_HOST") == "":
        logger.warning("Demo containers unavailable. Set STUDIO_DOCKER_HOST for Compose runtime support.")
    else:
        try:
            from app.services.studio_runtime import studio_runtime

            stale_demo_count = await asyncio.to_thread(studio_runtime.stop_expired_demo_previews)
            if stale_demo_count:
                print(f"[DemoRuntime] Removed {stale_demo_count} stale demo backend(s) after restart.")
        except Exception as demo_runtime_error:
            print(f"[DemoRuntime] Startup cleanup notice: {type(demo_runtime_error).__name__}")



    # Verify or auto-spawn Ollama daemon in background with CUDA

    try:

        import httpx, shutil, subprocess

        ollama_alive = False

        try:

            async with httpx.AsyncClient(timeout=1.0) as client:

                resp = await client.get("http://localhost:11434/api/tags")

                if resp.status_code == 200:

                    ollama_alive = True

        except Exception:

            ollama_alive = False



        if not ollama_alive and shutil.which("ollama"):

            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

            subprocess.Popen(

                ["ollama", "serve"],

                stdout=subprocess.DEVNULL,

                stderr=subprocess.DEVNULL,

                creationflags=flags

            )

            print("[Ollama Engine] Auto-initialized background service with CUDA GPU acceleration.")

        elif ollama_alive:

            print("[Ollama Engine] Local AI service connected (CUDA enabled).")

    except Exception as e_ollama:

        print(f"[Ollama Engine] Startup check notice: {e_ollama}")



    # Another worker can still own a live demo during a rolling restart.

    try:

        from datetime import datetime, timezone

        # Import in this scope before use. A later function-local import would otherwise
        # shadow the module-level factory and raise UnboundLocalError on startup.
        from app.core.database import AsyncSessionLocal

        from app.models.demo_session import DemoSession

        from app.core.local_project_manager import local_project_manager

        async with AsyncSessionLocal() as session:

            stmt = select(DemoSession).where(
                DemoSession.is_active.is_(True), DemoSession.expires_at <= datetime.now(timezone.utc)
            )

            active_demos = (await session.execute(stmt)).scalars().all()

            if active_demos:

                for demo in active_demos:

                    try:

                        local_project_manager.purge_demo_website_data(demo.template_id, wipe_reason="server_restart")

                        demo.is_active = False

                        demo.data_wiped = True

                        demo.wipe_reason = "server_restart"

                        demo.ended_at = datetime.now(timezone.utc)

                    except Exception as wipe_err:

                        print(f"⚠️ [DemoSession] Failed wiping demo on startup: {wipe_err}")

                await session.commit()

                print(f"🧹 [DemoSession] Cleared {len(active_demos)} active demo sessions on server startup.")

    except Exception as e_demo:

        print(f"[DemoSession] Startup check notice: {e_demo}")

    # Recover orphaned in-progress deployments left in 'building'/'queued' by a server restart
    try:
        from app.core.database import AsyncSessionLocal
        from app.models.deployment import Deployment
        from datetime import datetime, timezone

        async with AsyncSessionLocal() as session:
            stale_res = await session.execute(
                select(Deployment).where(Deployment.status.in_(["building", "queued"]))
            )
            stale_deps = stale_res.scalars().all()
            if stale_deps:
                now_str = datetime.now(timezone.utc).strftime("%H:%M:%S")
                for dep in stale_deps:
                    dep.status = "failed"
                    dep.health_status = "unhealthy"
                    dep.logs = (dep.logs or "").rstrip() + f"\n[{now_str}] [ERROR] Build interrupted by server restart. Click Redeploy or Auto-Heal to rebuild."
                await session.commit()
                print(f"🧹 [Deployments] Marked {len(stale_deps)} interrupted deployment(s) as failed on server startup.")
    except Exception as e_dep_cleanup:
        print(f"[Deployments] Startup cleanup notice: {e_dep_cleanup}")

    # Recover orphaned Studio builds left in 'running' by a server restart
    try:
        from app.core.database import AsyncSessionLocal
        from app.models.studio_build import StudioBuild

        async with AsyncSessionLocal() as session:
            stale_sb = await session.execute(
                select(StudioBuild).where(StudioBuild.status == "running")
            )
            stale_builds = stale_sb.scalars().all()
            if stale_builds:
                for sb in stale_builds:
                    sb.status = "failed"
                    if hasattr(sb, "error_message") and not sb.error_message:
                        sb.error_message = "Build interrupted by server restart."
                await session.commit()
                print(f"🧹 [StudioBuilds] Marked {len(stale_builds)} interrupted Studio build(s) as failed on server startup.")
    except Exception as e_sb_cleanup:
        print(f"[StudioBuilds] Startup cleanup notice: {e_sb_cleanup}")



    # Warm up Ultra-Fast In-Memory Catalog Engine in the background

    async def _warm_catalog_bg():

        try:

            from app.services.fast_catalog import fast_catalog

            async with AsyncSessionLocal() as bg_session:

                await fast_catalog.warm_up(bg_session)

                print(f"[FastCatalog] Pre-warmed {len(fast_catalog._catalog)} templates into RAM cache.")

        except Exception as e_cat:

            print(f"[FastCatalog] Background warm-up notice: {e_cat}")



    asyncio.create_task(_warm_catalog_bg())



    yield

    # Shutdown

    if getattr(app.state, "redis", None) is not None:

        try:

            await app.state.redis.aclose()

        except Exception:

            pass

    if commerce_engine is not None:

        await commerce_engine.dispose()



    # Wipe any active demo sessions on server shutdown

    try:

        from datetime import datetime, timezone

        from app.models.demo_session import DemoSession

        from app.core.local_project_manager import local_project_manager

        async with AsyncSessionLocal() as session:

            stmt = select(DemoSession).where(DemoSession.is_active == True)

            active_demos = (await session.execute(stmt)).scalars().all()

            if active_demos:

                for demo in active_demos:

                    try:

                        local_project_manager.purge_demo_website_data(demo.template_id, wipe_reason="server_shutdown")

                        demo.is_active = False

                        demo.data_wiped = True

                        demo.wipe_reason = "server_shutdown"

                        demo.ended_at = datetime.now(timezone.utc)

                    except Exception:

                        pass

                await session.commit()

                print(f"🧹 [DemoSession] Cleared {len(active_demos)} active demo sessions on server shutdown.")

    except Exception as e_demo_shut:

        print(f"⚠️ [DemoSession] Shutdown cleanup notice: {e_demo_shut}")



    print("🛑 Site Studio API shutting down")





def create_application() -> FastAPI:

    """Factory function to create the FastAPI app."""

    app = FastAPI(

        title=settings.APP_NAME,

        version=settings.APP_VERSION,

        description="AI-powered Website Template Marketplace API",

        docs_url="/docs" if settings.DEBUG else None,

        redoc_url="/redoc" if settings.DEBUG else None,

        openapi_url="/openapi.json" if settings.DEBUG else None,

        lifespan=lifespan,

    )



    from starlette.middleware.sessions import SessionMiddleware

    app.add_middleware(

        SessionMiddleware,

        secret_key=settings.SECRET_KEY,

        session_cookie="aisitestudio_session",

        same_site="none" if settings.ENVIRONMENT.lower() in ("production", "prod") else "lax",

        https_only=settings.ENVIRONMENT.lower() in ("production", "prod"),

    )



    app.add_middleware(

        CORSMiddleware,

        allow_origins=settings.ALLOWED_ORIGINS_LIST,

        allow_credentials=True,

        allow_methods=["*"],

        allow_headers=["*"],

    )



    if settings.ENVIRONMENT.lower() in ("production", "prod"):

        app.add_middleware(

            TrustedHostMiddleware,

            allowed_hosts=[

                "aisitestudio.com",

                "*.aisitestudio.com",

                "*.railway.app",

                "*.up.railway.app",

                "onrender.com",

                "*.onrender.com",

                "*.vercel.app",

                "api",

                "localhost",

                "127.0.0.1",

                "0.0.0.0",

                "testserver",

            ],

        )



    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        req_id = request.headers.get("x-request-id", "")
        valid_id = None
        if req_id:
            try:
                valid_id = str(uuid.UUID(req_id))
            except Exception:
                valid_id = None
        if not valid_id:
            valid_id = str(uuid.uuid4())
        
        request.state.request_id = valid_id
        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = valid_id
        elapsed = time.monotonic() - started
        if elapsed >= 2 or response.status_code >= 500:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            logger.warning("HTTP %s %s status=%s duration_ms=%.0f request_id=%s",
                           request.method, route, response.status_code, elapsed * 1000, valid_id)
        return response

    @app.middleware("http")
    async def custom_domain_host_middleware(request: Request, call_next):

        # Always let CORS preflight through — OPTIONS must reach CORSMiddleware

        if request.method == "OPTIONS":

            return await call_next(request)



        raw_host = request.headers.get("host", "").split(":")[0].strip().lower()

        platform_hosts = {
            "localhost", "127.0.0.1", "0.0.0.0", "testserver", "test",
            "api",
            # Render.com internal hosts
            "onrender.com",
        }

        path = request.url.path
        # Allow platform calls, API endpoints, docs, and direct asset routes to proceed normally
        if (
            raw_host in platform_hosts
            or raw_host.endswith(".onrender.com")
            or raw_host.endswith(".vercel.app")
            or path in ("/health", "/healthz")
            or path.startswith("/api/")
            or path.startswith("/internal/")
            or path.startswith("/docs")
            or path.startswith("/openapi")
            or path.startswith("/static")
            or path.startswith("/sites/")
        ):
            return await call_next(request)



        # Resolve custom domain or tenant subdomain directly to tenant workload

        from app.api.v1.routes.site_router import serve_tenant_workload

        try:

            return await serve_tenant_workload(site_identifier=raw_host, filepath=path.lstrip("/"), request=request)

        except Exception:

            return await call_next(request)



    @app.get("/internal/tls-authorize", include_in_schema=False)

    async def authorize_on_demand_tls(domain: str = ""):

        """Allow Caddy to issue certificates only for platform or verified tenant domains."""

        try:

            clean_domain = domain.strip().lower().rstrip(".").encode("idna").decode("ascii")

        except (UnicodeError, AttributeError):

            return PlainTextResponse("denied", status_code=403)

        if not clean_domain or len(clean_domain) > 253:

            return PlainTextResponse("denied", status_code=403)

        system_domains = {"aisitestudio.com", "www.aisitestudio.com", "app.aisitestudio.com", "api.aisitestudio.com"}
        if clean_domain in system_domains:
            return PlainTextResponse("ok", status_code=200)

        subdomain_part = None
        if clean_domain.endswith(".aisitestudio.com"):
            subdomain_part = clean_domain[:-len(".aisitestudio.com")]

        base_domain = clean_domain[4:] if clean_domain.startswith("www.") else clean_domain

        async with AsyncSessionLocal() as db:
            if subdomain_part:
                sub_res = await db.execute(
                    select(Deployment.id).where(
                        (Deployment.subdomain == subdomain_part) | (Deployment.site_id == subdomain_part.upper())
                    ).limit(1)
                )
                if sub_res.scalar_one_or_none():
                    return PlainTextResponse("ok", status_code=200)

            result = await db.execute(
                select(Domain.id)
                .join(Deployment, Deployment.id == Domain.deployment_id)
                .where(
                    Domain.domain == base_domain,
                    Domain.verification_status == "verified",
                    ((Domain.domain_type != "purchased") | (Domain.registrar_status.in_(["active", "completed", "registered"]))),
                    Deployment.provider == "local",
                )
                .limit(1)
            )
            if result.scalar_one_or_none():
                return PlainTextResponse("ok", status_code=200)

        return PlainTextResponse("denied", status_code=403)



    # ── Exception Handlers ────────────────────────────────────────────────────

    @app.exception_handler(RequestValidationError)

    async def validation_exception_handler(

        request: Request, exc: RequestValidationError

    ) -> JSONResponse:

        import pprint

        from fastapi.encoders import jsonable_encoder

        print("--- VALIDATION ERROR ---")

        pprint.pprint(exc.errors())

        print("------------------------")

        return JSONResponse(

            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,

            content={

                "detail": "Validation error",

                "errors": jsonable_encoder(exc.errors()),

            },

        )



    from starlette.exceptions import HTTPException as StarletteHTTPException



    @app.exception_handler(StarletteHTTPException)

    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:

        return JSONResponse(

            status_code=exc.status_code,

            content={"detail": exc.detail},

            headers=getattr(exc, "headers", None)

        )



    @app.exception_handler(Exception)

    async def general_exception_handler(

        request: Request, exc: Exception

    ) -> JSONResponse:

        logger.error("Unhandled request exception request_id=%s", getattr(request.state, "request_id", "unknown"),
                     exc_info=(type(exc), exc, exc.__traceback__))

        return JSONResponse(

            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,

            content={"detail": "Internal server error"},

        )



    # ── Routes ────────────────────────────────────────────────────────────────

    from app.api.v1.routes.site_router import router as site_workload_router

    app.include_router(api_router, prefix="/api/v1")

    app.include_router(site_workload_router)



    from fastapi.staticfiles import StaticFiles

    import os

    @app.get("/static/thumbnails/{filename:path}")
    async def get_or_generate_thumbnail(filename: str):
        import os
        from pathlib import Path
        from fastapi.responses import FileResponse, Response
        from app.services.screenshot_service import ScreenshotService, _THUMBNAILS_DIR
        svg_security_headers = {
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox",
            "Cross-Origin-Resource-Policy": "same-site",
        }

        clean_filename = os.path.basename(filename)
        file_path = _THUMBNAILS_DIR / clean_filename
        if file_path.is_file():
            return FileResponse(file_path, media_type="image/svg+xml", headers=svg_security_headers)

        alt_path = Path("static") / "thumbnails" / clean_filename
        if alt_path.is_file():
            return FileResponse(alt_path, media_type="image/svg+xml", headers=svg_security_headers)

        clean_id = clean_filename.replace(".svg", "").replace(".png", "")
        svg_content = ScreenshotService.generate_for_project(clean_id)
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(svg_content)
        except Exception:
            pass

        return Response(content=svg_content, media_type="image/svg+xml", headers=svg_security_headers)

    os.makedirs("static/thumbnails", exist_ok=True)

    app.mount("/static/thumbnails", StaticFiles(directory="static/thumbnails"), name="static_thumbnails")

    _PREVIEW_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")

    @app.get("/assets/{filepath:path}", include_in_schema=False)
    async def serve_preview_root_assets(filepath: str, request: Request):
        """
        Safety net for SPA preview assets requested at root /assets/... due to absolute paths.
        Inspects Referer to route to the correct live preview directory.
        F-01: Strict containment preventing directory traversal.
        """
        import tempfile
        import mimetypes
        import urllib.parse
        from pathlib import Path
        from fastapi.responses import FileResponse

        referer = request.headers.get("referer", "")
        match = re.search(r"/preview/live/([^/?#]+)", referer)
        if not match:
            return Response(status_code=404, content=b"Asset not found")

        target_id = match.group(1)
        if not _PREVIEW_ID_RE.match(target_id):
            return Response(status_code=400, content=b"Invalid preview target identifier")

        # Decode URL encoding to prevent %2e%2e traversal bypasses
        unquoted = urllib.parse.unquote(filepath)
        if "\x00" in unquoted or ".." in unquoted.replace("\\", "/").split("/"):
            return Response(status_code=403, content=b"Access denied: Path traversal detected")

        # Normalize relative path
        clean_rel = unquoted.lstrip("/\\")
        if not clean_rel or clean_rel.startswith(("/", "\\")):
            return Response(status_code=403, content=b"Access denied: Invalid asset path")

        live_root = (Path(tempfile.gettempdir()) / "ai_site_studio" / "live_previews").resolve()
        base_dir = (live_root / target_id).resolve()

        try:
            if not base_dir.is_relative_to(live_root) or not base_dir.is_dir():
                return Response(status_code=404, content=b"Preview directory not found")
        except (ValueError, RuntimeError):
            return Response(status_code=404, content=b"Preview directory not found")

        for sub in ["dist/assets", "frontend/dist/assets", "build/assets", "assets"]:
            candidate = (base_dir / sub / clean_rel).resolve()
            try:
                if candidate.is_file() and candidate.is_relative_to(base_dir):
                    mime, _ = mimetypes.guess_type(str(candidate))
                    return FileResponse(str(candidate), media_type=mime or "application/octet-stream")
            except (ValueError, RuntimeError):
                continue

        return Response(status_code=404, content=b"Asset not found")



    @app.api_route("/", methods=["GET", "HEAD"], tags=["Root"])

    async def root() -> dict:

        return {

            "message": "Welcome to Site Studio API",

            "docs": "/docs",

            "health": "/health"

        }



    @app.api_route("/healthz", methods=["GET", "HEAD"], tags=["Health"])
    async def healthz():
        """Lightweight dependency-free liveness probe (F-40)."""
        return {"status": "ok"}

    @app.api_route("/health", methods=["GET", "HEAD"], tags=["Health"])
    async def health_check(db: AsyncSession = Depends(get_db)):
        """Deep health check validating PostgreSQL database and Redis connectivity (F-40)."""
        from app.core.redis import check_redis_health
        from sqlalchemy import text
        from fastapi.responses import JSONResponse

        db_ok = False
        try:
            async with asyncio.timeout(2.0):
                await db.execute(text("SELECT 1"))
                db_ok = True
        except Exception as e:
            logger.warning(f"Health check DB probe failed: {e}")

        redis_info = await check_redis_health()
        redis_ok = bool(redis_info.get("connected", False))

        is_healthy = db_ok and (redis_ok or settings.ENVIRONMENT in ("development", "local", "test"))
        status_str = "ok" if is_healthy else "degraded"
        status_code = 200 if is_healthy else 503

        return JSONResponse(
            status_code=status_code,
            content={
                "status": status_str,
                "app": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "environment": settings.ENVIRONMENT,
                "database": "connected" if db_ok else "unreachable",
                "redis": redis_info,
            }
        )



    # ── Frontend Soft Navigation Redirects ─────────────────────────────────────

    @app.get("/marketplace", include_in_schema=False)

    @app.get("/marketplace/{path:path}", include_in_schema=False)

    async def redirect_marketplace(request: Request, path: str = ""):

        from fastapi.responses import RedirectResponse

        target = f"{settings.FRONTEND_URL}/marketplace"

        if path:

            target += f"/{path}"

        if request.url.query:

            target += f"?{request.url.query}"

        return RedirectResponse(url=target, status_code=307)



    @app.get("/preview", include_in_schema=False)

    @app.get("/checkout", include_in_schema=False)

    @app.get("/dashboard", include_in_schema=False)

    async def redirect_frontend_pages(request: Request):

        from fastapi.responses import RedirectResponse

        target = f"{settings.FRONTEND_URL}{request.url.path}"

        if request.url.query:

            target += f"?{request.url.query}"

        return RedirectResponse(url=target, status_code=307)



    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        return Response(status_code=204)

    return app


app = create_application()





if __name__ == "__main__":

    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)

