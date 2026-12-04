"""User authentication and CareLink patient authorization helpers."""
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CareLink, Patient, User


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve authenticated user; in Phase 2 this enforces JWT + httpOnly cookies."""
    # Phase 2 will replace this with strict JWT bearer/cookie validation;
    # for Phase 1 API verification, allow explicit X-Dev-User-Id or default local user in dev.
    user_id_hdr = request.headers.get("X-User-Id")
    if user_id_hdr and user_id_hdr.isdigit():
        u = db.get(User, int(user_id_hdr))
        if u and u.is_active:
            return u
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user")

    u = db.scalar(select(User).order_by(User.id))
    if u is None:
        u = User(email="local@swasthsaathi.local", full_name="Local User", is_active=True)
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def require_patient_access(
    patient_id: int,
    user: User,
    db: Session,
    allowed_roles: tuple[str, ...] = ("owner", "caregiver", "viewer"),
) -> tuple[Patient, CareLink]:
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    link = db.scalar(
        select(CareLink).where(CareLink.patient_id == patient_id, CareLink.user_id == user.id)
    )
    if not link or link.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return patient, link
