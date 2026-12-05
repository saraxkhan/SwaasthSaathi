"""Health, readiness, and version endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.core import extractor
from app.database import get_db
from app.schemas.schemas import HealthOut, VersionOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    tess_status = "unavailable"
    if getattr(extractor, "pytesseract", None) is not None:
        try:
            ver = extractor.pytesseract.get_tesseract_version()
            tess_status = str(ver)
        except Exception:
            tess_status = "not_found"

    return HealthOut(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        tesseract=tess_status,
        disclaimer=(
            "SwasthSaathi organises your records and reminders. "
            "It does not give medical advice. Confirm with your doctor or pharmacist."
        ),
    )


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@router.get("/version", response_model=VersionOut)
def version() -> VersionOut:
    return VersionOut(version=__version__, env=get_settings().env)
