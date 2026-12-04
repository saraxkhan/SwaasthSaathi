"""Caregiver invites, role management, privacy controls, and family dashboard endpoints."""
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.auth.security import generate_opaque_token, hash_token, limiter, utcnow
from app.database import get_db
from app.models import AuditLog, CareInvite, CareLink, DoseEvent, Medicine, Patient, Prescription, User
from app.services import schedule_service

router = APIRouter(tags=["family"])


class InviteCreateIn(BaseModel):
    role: str = Field(default="caregiver", pattern="^(caregiver|viewer)$")
    expires_hours: int = Field(default=24, ge=1, le=168)


class CaregiverUpdateIn(BaseModel):
    share_medicine_names: bool | None = None
    notify_prefs: dict | None = None
    role: str | None = Field(default=None, pattern="^(caregiver|viewer)$")


class LegacyCodeIn(BaseModel):
    family_code: str = Field(min_length=2, max_length=32)


@router.post("/patients/{patient_id}/invites", status_code=status.HTTP_201_CREATED)
def create_invite(
    patient_id: int,
    body: InviteCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    raw_token = generate_opaque_token(24)
    exp = utcnow() + timedelta(hours=body.expires_hours)
    inv = CareInvite(
        patient_id=p.id,
        created_by_user_id=user.id,
        token_hash=hash_token(raw_token),
        role=body.role,
        expires_at=exp,
    )
    db.add(inv)
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="create_invite", detail=f"role={body.role}"))
    db.commit()
    db.refresh(inv)
    return {
        "invite_id": inv.id,
        "token": raw_token,
        "invite_path": f"/invite/{raw_token}",
        "role": inv.role,
        "expires_at": inv.expires_at.isoformat(),
    }


@router.get("/patients/{patient_id}/invites")
def list_invites(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    invs = db.scalars(
        select(CareInvite).where(CareInvite.patient_id == p.id).order_by(CareInvite.id.desc())
    ).all()
    now = utcnow()
    return [
        {
            "id": i.id,
            "role": i.role,
            "expires_at": i.expires_at.isoformat(),
            "status": (
                "revoked"
                if i.revoked_at
                else "accepted"
                if i.used_at
                else "expired"
                if i.expires_at <= now
                else "pending"
            ),
        }
        for i in invs
    ]


@router.delete("/patients/{patient_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(
    patient_id: int,
    invite_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    inv = db.get(CareInvite, invite_id)
    if not inv or inv.patient_id != p.id:
        raise HTTPException(status_code=404, detail="Invite not found")
    inv.revoked_at = utcnow()
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="revoke_invite"))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invites/{token}/accept")
def accept_invite(
    token: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utcnow()
    inv = db.scalar(select(CareInvite).where(CareInvite.token_hash == hash_token(token)))
    if not inv or inv.revoked_at is not None or inv.used_at is not None or inv.expires_at <= now:
        raise HTTPException(status_code=400, detail="Invite is invalid, expired, or already used")

    existing = db.scalar(
        select(CareLink).where(CareLink.patient_id == inv.patient_id, CareLink.user_id == user.id)
    )
    if not existing:
        existing = CareLink(patient_id=inv.patient_id, user_id=user.id, role=inv.role)
        db.add(existing)
    inv.used_at = now
    inv.used_by_user_id = user.id
    db.add(AuditLog(user_id=user.id, patient_id=inv.patient_id, action="accept_invite", detail=f"role={inv.role}"))
    db.commit()
    return {"patient_id": inv.patient_id, "role": existing.role}


@router.post("/family/legacy-code")
@limiter.limit("5/minute")
def claim_legacy_code(
    request: Request,
    body: LegacyCodeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Migration helper: link via legacy family_code if configured on a migrated patient."""
    p = db.scalar(select(Patient).where(Patient.family_code == body.family_code.strip()))
    if not p:
        raise HTTPException(status_code=404, detail="No patient found for that code")
    existing = db.scalar(
        select(CareLink).where(CareLink.patient_id == p.id, CareLink.user_id == user.id)
    )
    if not existing:
        existing = CareLink(patient_id=p.id, user_id=user.id, role="viewer")
        db.add(existing)
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="claim_legacy_code"))
    db.commit()
    return {"patient_id": p.id, "role": existing.role}


@router.get("/patients/{patient_id}/caregivers")
def list_caregivers(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    links = db.scalars(select(CareLink).where(CareLink.patient_id == p.id)).all()
    out = []
    for lk in links:
        u = db.get(User, lk.user_id)
        if not u:
            continue
        out.append(
            {
                "link_id": lk.id,
                "user_id": u.id,
                "name": u.full_name or u.email or u.phone or f"User #{u.id}",
                "contact": u.email or u.phone or "",
                "role": lk.role,
                "share_medicine_names": lk.share_medicine_names,
                "notify_prefs": json.loads(lk.notify_prefs_json) if lk.notify_prefs_json else {},
            }
        )
    return out


@router.patch("/patients/{patient_id}/caregivers/{link_id}")
def update_caregiver(
    patient_id: int,
    link_id: int,
    body: CaregiverUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    lk = db.get(CareLink, link_id)
    if not lk or lk.patient_id != p.id or lk.role == "owner":
        raise HTTPException(status_code=404, detail="Caregiver link not found")
    if body.share_medicine_names is not None:
        lk.share_medicine_names = body.share_medicine_names
    if body.notify_prefs is not None:
        lk.notify_prefs_json = json.dumps(body.notify_prefs)
    if body.role is not None:
        lk.role = body.role
    db.commit()
    return {"link_id": lk.id, "role": lk.role, "share_medicine_names": lk.share_medicine_names}


@router.delete("/patients/{patient_id}/caregivers/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_caregiver(
    patient_id: int,
    link_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    lk = db.get(CareLink, link_id)
    if not lk or lk.patient_id != p.id or lk.role == "owner":
        raise HTTPException(status_code=404, detail="Caregiver link not found")
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="revoke_caregiver", detail=f"user_id={lk.user_id}"))
    db.delete(lk)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/caregiver/patients")
def caregiver_patients_overview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Caregiver home: linked patients with today's adherence and status chips."""
    links = db.scalars(select(CareLink).where(CareLink.user_id == user.id)).all()
    items = []
    for lk in links:
        p = db.get(Patient, lk.patient_id)
        if not p:
            continue
        sched = schedule_service.get_today_schedule(db, p, include_risk=False)
        refills, followups = schedule_service.get_refills_and_followups(db, p)
        missed_cnt = sum(1 for d in sched["doses"] if d["status"] == "missed")
        due_cnt = sum(1 for d in sched["doses"] if d["status"] == "due now")
        needs_attn = missed_cnt > 0 or len(refills) > 0
        if lk.role != "owner":
            db.add(AuditLog(user_id=user.id, patient_id=p.id, action="caregiver_view"))
        items.append(
            {
                "patient_id": p.id,
                "name": p.name,
                "age": p.age,
                "role": lk.role,
                "share_medicine_names": lk.share_medicine_names,
                "adherence_percent": sched["adherence_percent"],
                "missed_count": missed_cnt,
                "due_count": due_cnt,
                "refill_count": len(refills),
                "followup_count": len(followups),
                "status_chip": "needs_attention" if needs_attn else "on_track",
            }
        )
    db.commit()
    return items


@router.get("/patients/{patient_id}/activity")
def patient_activity_feed(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Recent activity feed (doses taken/missed/skipped, new prescriptions), respecting privacy."""
    p, link = require_patient_access(patient_id, user, db, audit_action="caregiver_view_activity")
    show_names = link.role == "owner" or link.share_medicine_names

    events = db.scalars(
        select(DoseEvent)
        .where(DoseEvent.patient_id == p.id, DoseEvent.status != "scheduled")
        .order_by(DoseEvent.scheduled_date.desc(), DoseEvent.scheduled_time.desc())
        .limit(25)
    ).all()
    med_map = {
        m.id: m.name
        for m in db.scalars(
            select(Medicine)
            .join(Prescription, Medicine.prescription_id == Prescription.id)
            .where(Prescription.patient_id == p.id)
        ).all()
    }
    feed = []
    for ev in events:
        med_label = med_map.get(ev.medicine_id, "Medicine") if show_names else "Scheduled medicine"
        feed.append(
            {
                "type": f"dose_{ev.status}",
                "timestamp": (ev.acted_at or ev.scheduled_at).isoformat(),
                "summary": f"{med_label} ({ev.scheduled_time}) — {ev.status}",
            }
        )

    rxs = db.scalars(
        select(Prescription)
        .where(Prescription.patient_id == p.id)
        .order_by(Prescription.id.desc())
        .limit(10)
    ).all()
    for rx in rxs:
        feed.append(
            {
                "type": "new_prescription",
                "timestamp": rx.created_at.isoformat(),
                "summary": f"Prescription saved ({rx.rx_date}, {len(rx.medicines)} medicine(s))",
            }
        )
    feed.sort(key=lambda x: x["timestamp"], reverse=True)
    return feed[:30]


class EmergencyCardIn(BaseModel):
    blood_group: str = ""
    allergies: str = ""
    emergency_contacts: str = ""
    notes: str = ""


@router.get("/patients/{patient_id}/emergency-card")
def get_emergency_card(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db)
    saved = json.loads(p.emergency_card_json) if p.emergency_card_json else {}
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(Prescription.patient_id == p.id, Medicine.paused.is_(False))
    ).all()
    return {
        "patient_id": p.id,
        "name": p.name,
        "age": p.age,
        "blood_group": saved.get("blood_group", ""),
        "allergies": saved.get("allergies", ""),
        "emergency_contacts": saved.get("emergency_contacts", ""),
        "notes": saved.get("notes", ""),
        "current_medicines": [f"{m.name} {m.dose}".strip() for m in meds],
        "label": "self-reported",
        "disclaimer": "Self-reported by patient/caregiver for quick reference. Confirm with a doctor.",
    }


@router.put("/patients/{patient_id}/emergency-card")
def update_emergency_card(
    patient_id: int,
    body: EmergencyCardIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    p.emergency_card_json = json.dumps(body.model_dump())
    db.commit()
    return get_emergency_card(patient_id, user, db)
