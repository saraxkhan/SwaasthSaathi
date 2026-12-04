"""FastAPI application factory for SwasthSaathi."""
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
from app.workers.scheduler import start_scheduler, stop_scheduler


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        if settings.env != "test":
            start_scheduler()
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
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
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
