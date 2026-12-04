"""Strict JWT + Cookie + CSRF authentication and CareLink RBAC enforcement."""
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.database import get_db
from app.models import AuditLog, CareLink, Patient, User

ACCESS_COOKIE = "ss_access"
REFRESH_COOKIE = "ss_refresh"
CSRF_COOKIE = "ss_csrf"


def _extract_bearer(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Require valid Bearer JWT or httpOnly ss_access cookie + CSRF double-submit on writes."""
    bearer = _extract_bearer(request)
    cookie_token = request.cookies.get(ACCESS_COOKIE)
    token = bearer or cookie_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    # Enforce CSRF double-submit check when authenticating via browser cookie on mutating methods
    if not bearer and cookie_token and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_cookie = request.cookies.get(CSRF_COOKIE, "")
        csrf_hdr = request.headers.get("X-CSRF-Token", "")
        if not csrf_cookie or not csrf_hdr or csrf_cookie != csrf_hdr:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF verification failed",
            )

    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account inactive or missing",
        )
    return user


def require_patient_access(
    patient_id: int,
    user: User,
    db: Session,
    allowed_roles: tuple[str, ...] = ("owner", "caregiver", "viewer"),
    audit_action: str | None = None,
) -> tuple[Patient, CareLink]:
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    link = db.scalar(
        select(CareLink).where(CareLink.patient_id == patient_id, CareLink.user_id == user.id)
    )
    if not link or link.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    if link.role != "owner" and audit_action:
        db.add(AuditLog(user_id=user.id, patient_id=patient.id, action=audit_action))
        db.commit()
    return patient, link
