"""FastAPI application factory for SwasthSaathi."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import doses, health, me, patients, scans
from app.config import get_settings
from app.database import init_db


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        yield

    application = FastAPI(
        title="SwasthSaathi API",
        version=__version__,
        description=(
            "Prescription record-keeping and reminder API. "
            "SwasthSaathi does not provide medical advice or diagnoses."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = "/api/v1"
    application.include_router(health.router, prefix=prefix)
    application.include_router(patients.router, prefix=prefix)
    application.include_router(scans.router, prefix=prefix)
    application.include_router(doses.router, prefix=prefix)
    application.include_router(me.router, prefix=prefix)

    return application


app = create_app()
