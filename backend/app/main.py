"""FastAPI application factory for SwasthSaathi with observability & security headers."""
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app import __version__
from app.api import auth, doses, family, health, me, patients, push, scans, vitals
from app.auth.security import limiter
from app.config import get_settings
from app.database import init_db
from app.services.schedule_service import warm_risk_model_async
from app.workers.scheduler import start_scheduler, stop_scheduler

logger = logging.getLogger("swasthsaathi.http")


def _configure_observability() -> None:
    settings = get_settings()
    if settings.sentry_dsn:
        try:
            import sentry_sdk

            def _scrub_phi(event, _hint):
                if "request" in event and "data" in event["request"]:
                    event["request"]["data"] = "[SCRUBBED]"
                return event

            sentry_sdk.init(dsn=settings.sentry_dsn, before_send=_scrub_phi, traces_sample_rate=0.05)
        except ImportError:
            pass


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_observability()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        if settings.env not in ("test", "worker"):
            start_scheduler()
            warm_risk_model_async()
        try:
            yield
        finally:
            stop_scheduler()

    application = FastAPI(
        title="SwasthSaathi API",
        version=__version__,
        description=(
            "Prescription record-keeping and reminder API. "
            "SwasthSaathi does not provide medical advice or diagnoses."
        ),
        lifespan=lifespan,
    )
    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def observability_and_security_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)

        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline';",
        )
        if settings.env == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        # Structured JSON access log without query params or body/PHI
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": req_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )
        return response

    prefix = "/api/v1"
    application.include_router(health.router, prefix=prefix)
    application.include_router(auth.router, prefix=prefix)
    application.include_router(patients.router, prefix=prefix)
    application.include_router(scans.router, prefix=prefix)
    application.include_router(doses.router, prefix=prefix)
    application.include_router(family.router, prefix=prefix)
    application.include_router(push.router, prefix=prefix)
    application.include_router(vitals.router, prefix=prefix)
    application.include_router(me.router, prefix=prefix)

    return application


app = create_app()
