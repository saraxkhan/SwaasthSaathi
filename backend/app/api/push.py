"""Push subscriptions, caregiver nudge, .ics calendar feed, and WhatsApp deep-link share."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, CareLink, Medicine, Prescription, PushSubscription, User
from app.services import push_service, schedule_service

router = APIRouter(tags=["push"])


class PushSubscribeIn(BaseModel):
    endpoint: str
    p256dh: str
    auth: str
    patient_id: int | None = None


class PushUnsubscribeIn(BaseModel):
    endpoint: str


class NudgeIn(BaseModel):
    message: str = ""


@router.get("/push/vapid-public-key")
def get_vapid_public_key():
    key = get_settings().vapid_public_key
    return {"public_key": key, "configured": bool(key)}


@router.post("/push/subscribe", status_code=status.HTTP_201_CREATED)
def subscribe_push(
    body: PushSubscribeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if existing:
        existing.user_id = user.id
        existing.p256dh = body.p256dh
        existing.auth = body.auth
        existing.patient_id = body.patient_id
    else:
        existing = PushSubscription(
            user_id=user.id,
            patient_id=body.patient_id,
            endpoint=body.endpoint,
            p256dh=body.p256dh,
            auth=body.auth,
        )
        db.add(existing)
    db.commit()
    return {"subscribed": True, "id": existing.id}


@router.delete("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe_push(
    body: PushUnsubscribeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id
        )
    )
    if existing:
        db.delete(existing)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/patients/{patient_id}/nudge")
def send_friendly_nudge(
    patient_id: int,
    body: NudgeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Caregiver sends a gentle reminder push to patient's owner account."""
    p, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner", "caregiver"))
    owner_links = db.scalars(
        select(CareLink).where(CareLink.patient_id == p.id, CareLink.role == "owner")
    ).all()
    msg = body.message.strip() or f"Friendly reminder for {p.name}: please check today's medicine schedule."
    delivered = 0
    for ol in owner_links:
        delivered += push_service.send_web_push(
            db, ol.user_id, f"Family nudge from {user.full_name or 'family'}", msg, url="/today"
        )
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="caregiver_nudge"))
    db.commit()
    return {"sent_to_subscriptions": delivered, "message": msg}


@router.get("/patients/{patient_id}/whatsapp-summary")
def get_whatsapp_summary(
    patient_id: int,
    phone: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, allowed_roles=("owner", "caregiver"))
    sched = schedule_service.get_today_schedule(db, p, include_risk=False)
    refills, _ = schedule_service.get_refills_and_followups(db, p)
    taken_cnt = sum(1 for d in sched["doses"] if d["status"] == "taken")
    total_cnt = len(sched["doses"])
    lines = [
        f"SwasthSaathi update for {p.name} ({sched['date']}):",
        f"Doses taken today: {taken_cnt}/{total_cnt} ({sched['adherence_percent']}%).",
    ]
    if link.role == "owner" or link.share_medicine_names:
        missed = [f"{d['time']} {d['name']} {d['dose']}" for d in sched["doses"] if d["status"] == "missed"]
        if missed:
            lines.append("Missed: " + ", ".join(missed))
        if refills:
            lines.append("Refills due soon: " + ", ".join(f"{r['name']} ({r['days_left']}d)" for r in refills))
    lines.append("Reminder aid only — not medical advice.")
    text = "\n".join(lines)
    return {"text": text, "whatsapp_url": push_service.build_whatsapp_share_link(text, phone=phone)}


@router.get("/patients/{patient_id}/calendar.ics")
def download_ics_calendar(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """RFC 5545 .ics calendar feed of daily medicines, refills, and follow-ups."""
    p, _link = require_patient_access(patient_id, user, db)
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(Prescription.patient_id == p.id, Medicine.paused.is_(False))
    ).all()
    _refills, followups = schedule_service.get_refills_and_followups(db, p, threshold_days=30)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SwasthSaathi//Schedule//EN",
        f"X-WR-CALNAME:SwasthSaathi - {p.name}",
    ]
    today_d = schedule_service.patient_now(p).date()
    for m in meds:
        start = date.fromisoformat(m.start_date)
        dur = min(m.duration_days or 30, 30)
        for tm in [t.strip() for t in (m.times_csv or "").split(",") if t.strip()]:
            hh, mm = tm.split(":")
            dtstart = datetime.combine(max(start, today_d), datetime.min.time()).replace(
                hour=int(hh), minute=int(mm)
            )
            lines += [
                "BEGIN:VEVENT",
                f"UID:med-{m.id}-{tm}@swasthsaathi.local",
                f"DTSTART:{dtstart.strftime('%Y%m%dT%H%M00')}",
                "DURATION:PT15M",
                f"RRULE:FREQ=DAILY;COUNT={dur}",
                f"SUMMARY:{m.name} {m.dose} ({m.food or 'scheduled'})",
                "DESCRIPTION:SwasthSaathi medicine reminder. Not medical advice.",
                "END:VEVENT",
            ]
    for fu in followups:
        due_d = date.fromisoformat(fu["due_on"])
        lines += [
            "BEGIN:VEVENT",
            f"UID:followup-{fu['prescription_id']}@swasthsaathi.local",
            f"DTSTART;VALUE=DATE:{due_d.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(due_d + timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:Doctor follow-up ({fu['doctor']})",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    ics_text = "\r\n".join(lines) + "\r\n"
    return Response(
        content=ics_text,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="swasthsaathi_{p.id}.ics"'},
    )
