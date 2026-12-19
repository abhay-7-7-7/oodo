import logging
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import register_exception_handlers
from app.modules.activity.router import router as activity_router
from app.modules.agripulse.router import router as agripulse_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.bookings.router import router as bookings_router
from app.modules.fairqueue.router import router as fairqueue_router
from app.modules.fieldproof.router import router as fieldproof_router
from app.modules.fieldproof.router import tamper_router as fieldproof_tamper_router
from app.modules.fleet.router import router as fleet_router
from app.modules.geo.router import demo_router as demo_router
from app.modules.geo.router import router as geo_router
from app.modules.intake.router import router as intake_router
from app.modules.jobs.router import router as jobs_router
from app.modules.master.router import router as master_router
from app.modules.money.router import router as money_router
from app.modules.notifications.router import router as notifications_router
from app.modules.reports.router import router as reports_router
from app.modules.tools.router import router as tools_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    req_logger = logging.getLogger("dharti.http")

    @app.middleware("http")
    async def request_id_logging_middleware(request: Request, call_next: Any) -> Any:
        req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
        request.state.request_id = req_id
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Request-ID"] = req_id
        req_logger.info(
            "request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    media_path = Path(settings.media_root)
    media_path.mkdir(parents=True, exist_ok=True)
    app.mount(settings.media_url_prefix, StaticFiles(directory=str(media_path)), name="media")

    prefix = settings.api_v1_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(master_router, prefix=prefix)
    app.include_router(fleet_router, prefix=prefix)
    app.include_router(geo_router, prefix=prefix)
    app.include_router(demo_router, prefix=prefix)
    app.include_router(intake_router, prefix=prefix)
    app.include_router(bookings_router, prefix=prefix)
    app.include_router(fairqueue_router, prefix=prefix)
    app.include_router(agripulse_router, prefix=prefix)
    app.include_router(jobs_router, prefix=prefix)
    app.include_router(fieldproof_router, prefix=prefix)
    app.include_router(fieldproof_tamper_router, prefix=prefix)
    app.include_router(tools_router, prefix=prefix)
    app.include_router(billing_router, prefix=prefix)
    app.include_router(money_router, prefix=prefix)
    app.include_router(reports_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(activity_router, prefix=prefix)

    @app.get(f"{prefix}/health", tags=["Health"])
    def health(db: Session = Depends(get_db)) -> dict[str, Any]:
        t0 = time.perf_counter()
        db.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        alembic_head: str | None = None
        try:
            alembic_head = db.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).scalar()
        except Exception:
            alembic_head = None

        showcase_version: str | None = None
        seeded_at: str | None = None
        try:
            from app.modules.agripulse.models import AgriPulseSetting

            sv = db.get(AgriPulseSetting, "showcase_version")
            sa = db.get(AgriPulseSetting, "showcase_seeded_at")
            showcase_version = str(sv.value) if sv and sv.value is not None else None
            seeded_at = str(sa.value) if sa and sa.value is not None else None
        except Exception:
            pass

        return {
            "status": "ok",
            "database": "ok",
            "db_latency_ms": db_latency_ms,
            "alembic_head": alembic_head,
            "showcase_version": showcase_version,
            "seeded_at": seeded_at,
            "demo_tools": bool(settings.demo_tools),
        }

    return app


app = create_app()
