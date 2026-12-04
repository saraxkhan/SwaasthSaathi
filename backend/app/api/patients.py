"""Patient, prescription, schedule, adherence, refill, risk, and export endpoints."""
import json
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.auth.security import decrypt_sensitive
from app.database import get_db
from app.models import Appointment, AuditLog, CareLink, Medicine, Patient, Prescription, User
from app.schemas import (
    AdherenceOut,
    FollowupAlertOut,
    MedicineOut,
    MedicineUpdateIn,
    PatientCreateIn,
    PatientOut,
    PatientUpdateIn,
    PrescriptionOut,
    RefillAlertOut,
    TodayScheduleOut,
)
from app.services import ocr_service, schedule_service

router = APIRouter(tags=["patients"])


def _patient_to_out(p: Patient, role: str) -> PatientOut:
    slots = json.loads(p.slot_times_json) if p.slot_times_json else None
    return PatientOut(
        id=p.id,
        name=p.name,
        age=p.age,
        family_code=p.family_code,
        timezone=p.timezone,
        slot_times=slots,
        quiet_start=p.quiet_start,
        quiet_end=p.quiet_end,
        paused_until=p.paused_until,
        role=role,
    )


def _medicine_to_out(m: Medicine) -> MedicineOut:
    return MedicineOut(
        id=m.id,
        prescription_id=m.prescription_id,
        name=m.name,
        generic_name=m.generic_name,
        dose=m.dose,
        form=m.form,
        times=[t for t in (m.times_csv or "").split(",") if t],
        food=m.food,
        duration_days=m.duration_days,
        start_date=m.start_date,
        notes=m.notes,
        confidence=m.confidence,
        needs_check=m.needs_check,
        paused=m.paused,
    )


@router.get("/patients", response_model=list[PatientOut])
def list_patients(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    links = db.scalars(select(CareLink).where(CareLink.user_id == user.id)).all()
    out = []
    for link in links:
        p = db.get(Patient, link.patient_id)
        if p:
            out.append(_patient_to_out(p, link.role))
    return out


@router.post("/patients", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    body: PatientCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    slot_json = json.dumps(body.slot_times) if body.slot_times else None
    p = Patient(
        name=body.name.strip(),
        age=body.age,
        timezone=body.timezone or "Asia/Kolkata",
        slot_times_json=slot_json,
    )
    db.add(p)
    db.flush()
    link = CareLink(user_id=user.id, patient_id=p.id, role="owner")
    db.add(link)
    db.commit()
    db.refresh(p)
    return _patient_to_out(p, "owner")


@router.get("/patients/{patient_id}", response_model=PatientOut)
def get_patient(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, audit_action="caregiver_view_today")
    return _patient_to_out(p, link.role)


@router.patch("/patients/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: int,
    body: PatientUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    if body.name is not None:
        p.name = body.name.strip()
    if body.age is not None:
        p.age = body.age
    if body.timezone is not None:
        p.timezone = body.timezone
    if body.slot_times is not None:
        p.slot_times_json = json.dumps(body.slot_times)
    if body.quiet_start is not None:
        p.quiet_start = body.quiet_start or None
    if body.quiet_end is not None:
        p.quiet_end = body.quiet_end or None
    if body.paused_until is not None:
        p.paused_until = body.paused_until
    if body.emergency_card is not None:
        p.emergency_card_json = json.dumps(body.emergency_card)
    db.commit()
    db.refresh(p)
    return _patient_to_out(p, link.role)


@router.delete("/patients/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_patient(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    for rx in p.prescriptions:
        ocr_service.safe_remove_file(rx.image_path)
    db.delete(p)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/patients/{patient_id}/prescriptions", response_model=list[PrescriptionOut])
def list_prescriptions(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, audit_action="caregiver_view_today")
    rxs = db.scalars(
        select(Prescription).where(Prescription.patient_id == p.id).order_by(Prescription.id.desc())
    ).all()
    out = []
    for r in rxs:
        meds = [_medicine_to_out(m) for m in r.medicines]
        if link.role != "owner" and not link.share_medicine_names:
            for m in meds:
                m.name = "Scheduled medicine"
                m.dose = ""
        out.append(
            PrescriptionOut(
                id=r.id,
                patient_id=r.patient_id,
                doctor=decrypt_sensitive(r.doctor),
                rx_date=r.rx_date,
                followup_days=r.followup_days,
                extraction_mode=r.extraction_mode,
                ai_suggested=r.ai_suggested,
                medicines=meds,
            )
        )
    return out


@router.patch("/medicines/{med_id}", response_model=MedicineOut)
def update_medicine(
    med_id: int,
    body: MedicineUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    med = db.get(Medicine, med_id)
    if not med:
        raise HTTPException(status_code=404, detail="Medicine not found")
    rx = db.get(Prescription, med.prescription_id)
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")
    require_patient_access(rx.patient_id, user, db, allowed_roles=("owner",))

    if body.name is not None:
        med.name = body.name.strip()
    if body.dose is not None:
        med.dose = body.dose.strip()
    if body.form is not None:
        med.form = body.form.strip()
    if body.times is not None:
        med.times_csv = ",".join(t.strip() for t in body.times if t.strip())
    if body.food is not None:
        med.food = body.food.strip()
    if body.duration_days is not None:
        med.duration_days = body.duration_days
    if body.notes is not None:
        med.notes = body.notes
    if body.paused is not None:
        med.paused = body.paused
    db.commit()
    db.refresh(med)
    return _medicine_to_out(med)


@router.delete("/medicines/{med_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_medicine(
    med_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    med = db.get(Medicine, med_id)
    if not med:
        raise HTTPException(status_code=404, detail="Medicine not found")
    rx = db.get(Prescription, med.prescription_id)
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")
    require_patient_access(rx.patient_id, user, db, allowed_roles=("owner",))
    db.delete(med)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/patients/{patient_id}/today", response_model=TodayScheduleOut)
def get_today(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, audit_action="caregiver_view_today")
    data = schedule_service.get_today_schedule(db, p)
    if link.role != "owner" and not link.share_medicine_names:
        for d in data["doses"]:
            d["name"] = "Scheduled medicine"
            d["dose"] = ""
    return TodayScheduleOut(**data)


@router.get("/patients/{patient_id}/schedule")
def get_schedule_range(
    patient_id: int,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, link = require_patient_access(patient_id, user, db, audit_action="caregiver_view_today")
    today_d = schedule_service.patient_now(p).date()
    start_d = from_date or (today_d - timedelta(days=6))
    end_d = to_date or today_d
    if (end_d - start_d).days > 90:
        raise HTTPException(status_code=400, detail="Schedule range cannot exceed 90 days")

    days = []
    cur = start_d
    while cur <= end_d:
        fake_now = datetime.combine(cur, datetime.min.time()) + timedelta(hours=12)
        if cur == today_d:
            fake_now = schedule_service.patient_now(p)
        sched = schedule_service.get_today_schedule(db, p, now_override=fake_now, include_risk=(cur == today_d))
        if link.role != "owner" and not link.share_medicine_names:
            for d in sched["doses"]:
                d["name"] = "Scheduled medicine"
                d["dose"] = ""
        days.append(sched)
        cur += timedelta(days=1)
    return {"patient_id": p.id, "from": start_d.isoformat(), "to": end_d.isoformat(), "days": days}


@router.get("/patients/{patient_id}/adherence", response_model=AdherenceOut)
def get_adherence(
    patient_id: int,
    range_str: str = Query(default="30d", alias="range", pattern="^(7d|30d|90d)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db)
    days = int(range_str.rstrip("d"))
    return AdherenceOut(**schedule_service.get_adherence_summary(db, p, days))


@router.get("/patients/{patient_id}/risk")
def get_risk_scores(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db)
    sched = schedule_service.get_today_schedule(db, p, include_risk=True)
    return {
        "patient_id": p.id,
        "date": sched["date"],
        "disclaimer": (
            "Missed-dose risk estimates are trained on synthetic data and personalised from your log. "
            "They suggest extra reminders only and are not medical advice."
        ),
        "doses": [
            {
                "dose_event_id": d["dose_event_id"],
                "time": d["time"],
                "name": d["name"],
                "risk": d["risk"],
                "high_risk": d["high_risk"],
            }
            for d in sched["doses"]
        ],
    }


@router.get("/patients/{patient_id}/refills", response_model=list[RefillAlertOut])
def get_refills(
    patient_id: int,
    threshold_days: int = Query(default=3, ge=0, le=30),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db)
    refills, _ = schedule_service.get_refills_and_followups(db, p, threshold_days=threshold_days)
    return [RefillAlertOut(**r) for r in refills]


@router.get("/patients/{patient_id}/followups", response_model=list[FollowupAlertOut])
def get_followups(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db)
    _, followups = schedule_service.get_refills_and_followups(db, p)
    return [FollowupAlertOut(**f) for f in followups]


@router.get("/patients/{patient_id}/duplicates")
def get_duplicate_ingredients(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Neutral notice when >=2 active medicines share the same generic ingredient."""
    from app.services import medicine_catalog

    p, _ = require_patient_access(patient_id, user, db)
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(Prescription.patient_id == p.id, Medicine.paused.is_(False))
    ).all()
    warnings = medicine_catalog.find_duplicate_ingredients(
        [{"name": m.name, "generic_name": m.generic_name} for m in meds]
    )
    return {"warnings": warnings}


class AppointmentIn(BaseModel):
    doctor: str
    due_on: str
    notes: str = ""


@router.post("/patients/{patient_id}/followups", response_model=FollowupAlertOut, status_code=status.HTTP_201_CREATED)
def add_custom_followup(
    patient_id: int,
    body: AppointmentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    from app.core import extractor

    norm_date = extractor.normalize_date(body.due_on)
    if not norm_date:
        raise HTTPException(status_code=400, detail="Invalid date format (use YYYY-MM-DD or DD/MM/YYYY)")
    appt = Appointment(patient_id=p.id, doctor=body.doctor.strip(), due_on=norm_date, notes=body.notes.strip())
    db.add(appt)
    db.commit()
    db.refresh(appt)
    today_d = schedule_service.patient_now(p).date()
    return FollowupAlertOut(
        prescription_id=100000 + appt.id,
        doctor=appt.doctor,
        due_on=appt.due_on,
        days_left=(date.fromisoformat(appt.due_on) - today_d).days,
    )


@router.get("/patients/{patient_id}/export")
def export_patient_data(
    patient_id: int,
    format: str = Query(default="json", pattern="^(csv|json|pdf)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner", "caregiver"))
    db.add(AuditLog(user_id=user.id, patient_id=p.id, action="export_data", detail=f"format={format}"))
    db.commit()

    if format == "csv":
        content = schedule_service.export_patient_csv(db, p)
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="swasthsaathi_patient_{p.id}.csv"'},
        )
    if format == "pdf":
        pdf_bytes = schedule_service.export_patient_pdf_bytes(db, p)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="swasthsaathi_patient_{p.id}.pdf"'},
        )
    json_str = schedule_service.export_patient_json(db, p)
    return Response(
        content=json_str,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="swasthsaathi_patient_{p.id}.json"'},
    )
