import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import engine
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
    def health() -> dict[str, str | bool]:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok", "demo_tools": bool(settings.demo_tools)}

    return app


app = create_app()
