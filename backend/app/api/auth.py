"""Authentication endpoints: signup, login, OTP, refresh rotation, logout, profile & consent."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.deps import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE, get_current_user
from app.auth.security import (
    create_access_token,
    generate_opaque_token,
    get_otp_provider,
    hash_password,
    hash_token,
    limiter,
    utcnow,
    verify_password,
)
from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, OtpCode, RefreshToken, User

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupIn(BaseModel):
    email: str | None = None
    phone: str | None = None
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)
    preferred_lang: str = "en"
    consent_accepted: bool = False


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class OtpRequestIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)


class OtpVerifyIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    code: str = Field(min_length=6, max_length=6)
    full_name: str = ""
    consent_accepted: bool = False


class ProfileUpdateIn(BaseModel):
    full_name: str | None = None
    preferred_lang: str | None = None
    large_text_pct: int | None = Field(default=None, ge=100, le=150)
    elder_mode: bool | None = None
    consent_accepted: bool | None = None


def _user_dict(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "phone": u.phone,
        "full_name": u.full_name,
        "preferred_lang": u.preferred_lang,
        "large_text_pct": u.large_text_pct,
        "elder_mode": u.elder_mode,
        "consent_accepted_at": u.consent_accepted_at.isoformat() if u.consent_accepted_at else None,
        "is_demo": u.is_demo,
    }


def _issue_session(response: Response, db: Session, user: User) -> dict:
    settings = get_settings()
    access = create_access_token(user.id)
    refresh_raw = generate_opaque_token(32)
    csrf_token = generate_opaque_token(24)
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_raw),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
    )
    db.add(rt)
    db.commit()

    is_prod = settings.env == "production"
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.access_token_minutes * 60,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_raw,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.refresh_token_days * 86400,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        httponly=False,
        secure=is_prod,
        samesite="lax",
        max_age=settings.refresh_token_days * 86400,
        path="/",
    )
    return {
        "access_token": access,
        "refresh_token": refresh_raw,
        "csrf_token": csrf_token,
        "token_type": "bearer",
        "user": _user_dict(user),
    }


@router.post("/signup", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def signup(
    request: Request,
    body: SignupIn,
    response: Response,
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower() if body.email else None
    phone = body.phone.strip() if body.phone else None
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Provide an email address or phone number")
    if not body.consent_accepted:
        raise HTTPException(status_code=400, detail="Explicit data consent is required to create an account")

    if email and db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email already registered")
    if phone and db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(status_code=409, detail="Phone number already registered")

    u = User(
        email=email,
        phone=phone,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        preferred_lang=body.preferred_lang,
        consent_accepted_at=utcnow(),
        is_active=True,
    )
    db.add(u)
    db.flush()
    db.add(AuditLog(user_id=u.id, action="signup", ip_address=request.client.host if request.client else ""))
    db.commit()
    db.refresh(u)
    return _issue_session(response, db, u)


@router.post("/login")
@limiter.limit("15/minute")
def login(
    request: Request,
    body: LoginIn,
    response: Response,
    db: Session = Depends(get_db),
):
    ident = body.identifier.strip()
    u = db.scalar(select(User).where(or_(User.email == ident.lower(), User.phone == ident)))
    now = utcnow()

    if u and u.locked_until and now < u.locked_until:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed attempts. Try again later.",
        )

    if not u or not verify_password(body.password, u.password_hash):
        if u:
            u.failed_login_attempts += 1
            if u.failed_login_attempts >= 5:
                backoff_mins = min(15 * (2 ** (u.failed_login_attempts - 5)), 120)
                u.locked_until = now + timedelta(minutes=backoff_mins)
            db.add(AuditLog(user_id=u.id, action="login_failed", ip_address=request.client.host if request.client else ""))
            db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    u.failed_login_attempts = 0
    u.locked_until = None
    db.add(AuditLog(user_id=u.id, action="login", ip_address=request.client.host if request.client else ""))
    db.commit()
    return _issue_session(response, db, u)


@router.post("/otp/request")
@limiter.limit("5/minute")
def request_otp(
    request: Request,
    body: OtpRequestIn,
    db: Session = Depends(get_db),
):
    ident = body.identifier.strip().lower() if "@" in body.identifier else body.identifier.strip()
    code = f"{secrets.randbelow(1000000):06d}"
    otp = OtpCode(
        identifier=ident,
        code_hash=hash_token(code),
        expires_at=utcnow() + timedelta(minutes=10),
    )
    db.add(otp)
    db.commit()
    get_otp_provider().send_otp(ident, code)
    out: dict = {"sent": True, "expires_in_seconds": 600}
    if get_settings().env in ("development", "test"):
        out["dev_otp"] = code
    return out


@router.post("/otp/verify")
@limiter.limit("10/minute")
def verify_otp(
    request: Request,
    body: OtpVerifyIn,
    response: Response,
    db: Session = Depends(get_db),
):
    ident = body.identifier.strip().lower() if "@" in body.identifier else body.identifier.strip()
    now = utcnow()
    otp = db.scalar(
        select(OtpCode)
        .where(OtpCode.identifier == ident, OtpCode.used_at.is_(None), OtpCode.expires_at > now)
        .order_by(OtpCode.id.desc())
    )
    if not otp or otp.code_hash != hash_token(body.code.strip()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired OTP")

    otp.used_at = now
    u = db.scalar(select(User).where(or_(User.email == ident, User.phone == ident)))
    if not u:
        if not body.consent_accepted:
            raise HTTPException(status_code=400, detail="Explicit data consent is required")
        u = User(
            email=ident if "@" in ident else None,
            phone=None if "@" in ident else ident,
            full_name=body.full_name.strip(),
            consent_accepted_at=now,
            is_active=True,
        )
        db.add(u)
        db.flush()
    db.add(AuditLog(user_id=u.id, action="otp_login", ip_address=request.client.host if request.client else ""))
    db.commit()
    db.refresh(u)
    return _issue_session(response, db, u)


@router.post("/refresh")
def refresh_tokens(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = None,
):
    raw = request.cookies.get(REFRESH_COOKIE) or refresh_token
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing")
    rec = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    now = utcnow()
    if not rec or rec.revoked_at is not None or rec.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    user = db.get(User, rec.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    # Rotate: revoke current refresh token and issue a fresh pair
    rec.revoked_at = now
    db.commit()
    return _issue_session(response, db, user)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        rec = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
        if rec and rec.revoked_at is None:
            rec.revoked_at = utcnow()
            db.commit()
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"logged_out": True}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return _user_dict(user)


@router.patch("/me")
def update_me(
    body: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.preferred_lang is not None:
        user.preferred_lang = body.preferred_lang
    if body.large_text_pct is not None:
        user.large_text_pct = body.large_text_pct
    if body.elder_mode is not None:
        user.elder_mode = body.elder_mode
    if body.consent_accepted is True and user.consent_accepted_at is None:
        user.consent_accepted_at = utcnow()
    db.commit()
    db.refresh(user)
    return _user_dict(user)


@router.post("/demo")
def start_demo_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """One-click sandboxed demo account loading 'Ramesh Kumar' without signing up."""
    from datetime import date

    from app.core import extractor
    from app.models import CareLink, DoseEvent, Medicine, Patient, Prescription, Vital
    from app.services import schedule_service
    from make_sample import LINES

    demo_email = "demo@swasthsaathi.local"
    user = db.scalar(select(User).where(User.email == demo_email))
    if not user:
        user = User(
            email=demo_email,
            full_name="Ramesh Kumar (Demo)",
            preferred_lang="en",
            consent_accepted_at=utcnow(),
            is_active=True,
            is_demo=True,
        )
        db.add(user)
        db.flush()

    link = db.scalar(select(CareLink).where(CareLink.user_id == user.id))
    if link:
        patient_id = link.patient_id
    else:
        p = Patient(name="Ramesh Kumar", age=62, family_code="RK62", timezone="Asia/Kolkata")
        db.add(p)
        db.flush()
        db.add(CareLink(user_id=user.id, patient_id=p.id, role="owner"))

        start_d = (date.today() - timedelta(days=13)).isoformat()
        parsed = extractor.parse_prescription("\n".join(LINES))
        rx = Prescription(
            patient_id=p.id,
            doctor=parsed.get("doctor") or "Dr. Anil Verma",
            rx_date=parsed.get("date") or start_d,
            followup_days=parsed.get("followup_days") or 14,
            raw_text="\n".join(LINES),
            extraction_mode="rules",
        )
        db.add(rx)
        db.flush()

        today_iso = date.today().isoformat()
        for m in parsed["medicines"]:
            med = Medicine(
                prescription_id=rx.id,
                name=m["name"],
                generic_name=m["name"],
                dose=m["dose"],
                times_csv=",".join(m["times"]),
                food=m["food"],
                duration_days=m["duration_days"],
                start_date=start_d,
                confidence=95.0,
                needs_check=False,
            )
            db.add(med)
            db.flush()
            if "08:00" in m["times"]:
                db.add(
                    DoseEvent(
                        patient_id=p.id,
                        medicine_id=med.id,
                        scheduled_date=today_iso,
                        scheduled_time="08:00",
                        scheduled_at=utcnow().replace(hour=8, minute=0, second=0, microsecond=0),
                        status="taken",
                        acted_at=utcnow(),
                    )
                )

        db.add(
            Vital(
                patient_id=p.id,
                vital_type="bp",
                value_primary=128,
                value_secondary=82,
                unit="mmHg",
                context="resting",
                target_min=90,
                target_max=135,
            )
        )
        db.commit()
        schedule_service.ensure_dose_events_for_date(db, p, date.today())
        patient_id = p.id

    db.add(
        AuditLog(
            user_id=user.id,
            patient_id=patient_id,
            action="demo_session",
            ip_address=request.client.host if request.client else "",
        )
    )
    db.commit()
    session_payload = _issue_session(response, db, user)
    session_payload["patient_id"] = patient_id
    return session_payload
