"""Schedule generation, adherence metrics, missed-dose risk scoring, and export helpers."""
import csv
import io
import json
import threading
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import extractor, risk
from app.models import Appointment, DoseEvent, Medicine, Patient, Prescription, Vital

_RISK_LOCK = threading.Lock()
_RISK_MODEL: Any = None
_RISK_WARMING = False


def _warm_risk_worker() -> None:
    global _RISK_MODEL, _RISK_WARMING
    try:
        model = risk.train_default()
        with _RISK_LOCK:
            _RISK_MODEL = model
    finally:
        with _RISK_LOCK:
            _RISK_WARMING = False


def warm_risk_model_async() -> None:
    """Start training the missed-dose risk model in a background thread once."""
    global _RISK_WARMING
    with _RISK_LOCK:
        if _RISK_MODEL is not None or _RISK_WARMING:
            return
        _RISK_WARMING = True
    threading.Thread(target=_warm_risk_worker, name="risk-model-warmup", daemon=True).start()


def get_risk_model_if_ready() -> Any:
    """Return the cached risk model without blocking HTTP requests; warm in background if needed."""
    with _RISK_LOCK:
        if _RISK_MODEL is not None:
            return _RISK_MODEL
    warm_risk_model_async()
    return None


@lru_cache(maxsize=1)
def get_risk_model():
    global _RISK_MODEL
    with _RISK_LOCK:
        if _RISK_MODEL is not None:
            return _RISK_MODEL
    model = risk.train_default()
    with _RISK_LOCK:
        _RISK_MODEL = model
    return model


def patient_now(patient: Patient, now_override: datetime | None = None) -> datetime:
    if now_override is not None:
        return now_override
    tz_name = patient.timezone or "Asia/Kolkata"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    return datetime.now(tz).replace(tzinfo=None)


def ensure_dose_events_for_date(db: Session, patient: Patient, day: date) -> list[DoseEvent]:
    """Ensure scheduled DoseEvent rows exist for every active medicine slot on `day`."""
    meds = (
        db.scalars(
            select(Medicine)
            .join(Prescription, Medicine.prescription_id == Prescription.id)
            .where(Prescription.patient_id == patient.id, Medicine.paused.is_(False))
        )
        .all()
    )
    day_iso = day.isoformat()
    existing = {
        (e.medicine_id, e.scheduled_time): e
        for e in db.scalars(
            select(DoseEvent).where(DoseEvent.patient_id == patient.id, DoseEvent.scheduled_date == day_iso)
        ).all()
    }
    created = False
    for med in meds:
        if not med.times_csv:
            continue
        start = date.fromisoformat(med.start_date)
        end = start + timedelta(days=med.duration_days or 3650)
        if not (start <= day < end):
            continue
        for tm in [t.strip() for t in med.times_csv.split(",") if t.strip()]:
            if (med.id, tm) not in existing:
                sched_dt = datetime.fromisoformat(f"{day_iso}T{tm}")
                ev = DoseEvent(
                    patient_id=patient.id,
                    medicine_id=med.id,
                    scheduled_date=day_iso,
                    scheduled_time=tm,
                    scheduled_at=sched_dt,
                    status="scheduled",
                )
                db.add(ev)
                existing[(med.id, tm)] = ev
                created = True
    if created:
        db.commit()
    return sorted(existing.values(), key=lambda e: e.scheduled_time)


def compute_display_status(ev: DoseEvent, now: datetime) -> str:
    if ev.status in ("taken", "skipped"):
        return ev.status
    if ev.status == "snoozed":
        if ev.snoozed_until and now <= ev.snoozed_until:
            return "snoozed"
    if now > ev.scheduled_at + timedelta(hours=2):
        return "missed"
    if now >= ev.scheduled_at - timedelta(minutes=15):
        return "due now"
    return "upcoming"


def build_risk_history_from_events(
    db: Session, patient: Patient, now: datetime, days_back: int = 21
) -> list[dict[str, Any]]:
    start_day = (now.date() - timedelta(days=days_back)).isoformat()
    end_day = now.date().isoformat()
    events = (
        db.scalars(
            select(DoseEvent)
            .where(
                DoseEvent.patient_id == patient.id,
                DoseEvent.scheduled_date >= start_day,
                DoseEvent.scheduled_date <= end_day,
            )
            .order_by(DoseEvent.scheduled_date, DoseEvent.scheduled_time)
        )
        .all()
    )
    grouped: dict[tuple[str, str], list[DoseEvent]] = {}
    for ev in events:
        grouped.setdefault((ev.scheduled_date, ev.scheduled_time), []).append(ev)

    by_day: dict[str, list[str]] = {}
    for d_iso, tm in grouped:
        by_day.setdefault(d_iso, []).append(tm)

    hist: list[dict[str, Any]] = []
    for d_iso in sorted(by_day):
        slots = sorted(set(by_day[d_iso]))
        d_ord = date.fromisoformat(d_iso).toordinal()
        for idx, tm in enumerate(slots):
            slot_events = grouped[(d_iso, tm)]
            ok = all(e.status == "taken" for e in slot_events)
            hist.append(
                {
                    "day": d_ord,
                    "time": tm,
                    "taken": ok,
                    "n_day": len(slots),
                    "idx": idx,
                }
            )
    return hist


def get_today_schedule(
    db: Session, patient: Patient, now_override: datetime | None = None, include_risk: bool = True
) -> dict[str, Any]:
    now = patient_now(patient, now_override)
    events = ensure_dose_events_for_date(db, patient, now.date())
    med_map = {
        m.id: m
        for m in db.scalars(
            select(Medicine)
            .join(Prescription, Medicine.prescription_id == Prescription.id)
            .where(Prescription.patient_id == patient.id)
        ).all()
    }

    risk_by_time: dict[str, float] = {}
    if include_risk and events:
        model = get_risk_model_if_ready()
        if model is not None:
            hist = build_risk_history_from_events(db, patient, now)
            pos = {(h["day"], h["time"]): i for i, h in enumerate(hist)}
            today_ord = now.date().toordinal()
            for ev in events:
                i = pos.get((today_ord, ev.scheduled_time))
                if i is not None and ev.scheduled_time not in risk_by_time:
                    feat = np.array([risk.make_features(hist, i)], float)
                    risk_by_time[ev.scheduled_time] = round(float(model.predict_proba(feat)[0, 1]), 3)

    doses = []
    for ev in events:
        med = med_map.get(ev.medicine_id)
        if not med:
            continue
        disp = compute_display_status(ev, now)
        r_val = risk_by_time.get(ev.scheduled_time)
        doses.append(
            {
                "dose_event_id": ev.id,
                "med_id": med.id,
                "name": med.name,
                "dose": med.dose,
                "form": med.form,
                "time": ev.scheduled_time,
                "date": ev.scheduled_date,
                "food": med.food,
                "status": disp,
                "risk": r_val,
                "high_risk": bool(r_val is not None and r_val >= risk.HIGH_RISK and disp != "taken"),
                "skip_reason": ev.skip_reason,
                "snoozed_until": ev.snoozed_until,
            }
        )

    elapsed = [d for d in doses if d["status"] != "upcoming"]
    adh = 100.0 if not elapsed else round(100.0 * sum(d["status"] == "taken" for d in elapsed) / len(elapsed), 1)
    return {
        "patient_id": patient.id,
        "date": now.date().isoformat(),
        "timezone": patient.timezone or "Asia/Kolkata",
        "adherence_percent": adh,
        "doses": doses,
        "disclaimer": (
            "SwasthSaathi organises your records and reminders. "
            "It does not give medical advice. Confirm with your doctor or pharmacist."
        ),
    }


def apply_dose_action(
    db: Session,
    event: DoseEvent,
    action: str,
    reason: str = "",
    snooze_minutes: int = 15,
    client_event_id: str | None = None,
    acted_at: datetime | None = None,
) -> DoseEvent:
    """Apply take/skip/snooze/undo idempotently; earliest 'taken' wins for offline sync."""
    if client_event_id:
        existing = db.scalar(select(DoseEvent).where(DoseEvent.client_event_id == client_event_id))
        if existing and existing.id == event.id:
            return event

    if acted_at is not None:
        ts = acted_at.astimezone(timezone.utc).replace(tzinfo=None) if acted_at.tzinfo else acted_at
    else:
        ts = datetime.now(timezone.utc).replace(tzinfo=None)
    if action == "take":
        if event.status == "taken" and event.acted_at:
            ev_ts = event.acted_at.replace(tzinfo=None) if event.acted_at.tzinfo else event.acted_at
            if ev_ts <= ts:
                return event
        event.status = "taken"
        event.acted_at = ts
        event.skip_reason = None
        event.snoozed_until = None
    elif action == "skip":
        if event.status == "taken" and client_event_id:
            return event  # earliest 'taken' wins over offline skip
        event.status = "skipped"
        event.acted_at = ts
        event.skip_reason = reason or "user_skipped"
        event.snoozed_until = None
    elif action == "snooze":
        event.status = "snoozed"
        event.acted_at = ts
        event.snoozed_until = ts + timedelta(minutes=snooze_minutes)
    elif action == "undo":
        event.status = "scheduled"
        event.acted_at = None
        event.skip_reason = None
        event.snoozed_until = None
    else:
        raise ValueError(f"Unknown dose action: {action}")

    if client_event_id and not event.client_event_id:
        event.client_event_id = client_event_id
    db.commit()
    db.refresh(event)
    return event


def get_adherence_summary(db: Session, patient: Patient, range_days: int = 30) -> dict[str, Any]:
    now = patient_now(patient)
    start_day = now.date() - timedelta(days=range_days - 1)
    for offset in range(range_days):
        ensure_dose_events_for_date(db, patient, start_day + timedelta(days=offset))

    events = (
        db.scalars(
            select(DoseEvent)
            .where(
                DoseEvent.patient_id == patient.id,
                DoseEvent.scheduled_date >= start_day.isoformat(),
                DoseEvent.scheduled_date <= now.date().isoformat(),
            )
            .order_by(DoseEvent.scheduled_date, DoseEvent.scheduled_time)
        )
        .all()
    )
    meds = {
        m.id: m.name
        for m in db.scalars(
            select(Medicine)
            .join(Prescription, Medicine.prescription_id == Prescription.id)
            .where(Prescription.patient_id == patient.id)
        ).all()
    }

    taken = missed = skipped = 0
    daily_stats: dict[str, dict[str, int]] = {}
    slot_misses: dict[str, int] = {}
    med_stats: dict[str, dict[str, int]] = {}

    for ev in events:
        st = compute_display_status(ev, now)
        if st == "upcoming":
            continue
        d_bucket = daily_stats.setdefault(ev.scheduled_date, {"taken": 0, "total": 0})
        d_bucket["total"] += 1
        m_name = meds.get(ev.medicine_id, "Medicine")
        m_bucket = med_stats.setdefault(m_name, {"taken": 0, "total": 0})
        m_bucket["total"] += 1
        if st == "taken":
            taken += 1
            d_bucket["taken"] += 1
            m_bucket["taken"] += 1
        elif st == "skipped":
            skipped += 1
        elif st == "missed":
            missed += 1
            slot_misses[ev.scheduled_time] = slot_misses.get(ev.scheduled_time, 0) + 1

    total_due = taken + missed + skipped + sum(
        1 for ev in events if compute_display_status(ev, now) in ("due now", "snoozed")
    )
    adh = 100.0 if total_due == 0 else round(100.0 * taken / total_due, 1)

    best_streak = curr_streak = 0
    for d_iso in sorted(daily_stats):
        b = daily_stats[d_iso]
        if b["total"] > 0 and b["taken"] == b["total"]:
            curr_streak += 1
            best_streak = max(best_streak, curr_streak)
        else:
            curr_streak = 0

    most_missed_slot = max(slot_misses, key=lambda k: slot_misses[k]) if slot_misses else None
    return {
        "patient_id": patient.id,
        "range_days": range_days,
        "adherence_percent": adh,
        "taken_count": taken,
        "missed_count": missed,
        "skipped_count": skipped,
        "total_due": total_due,
        "current_streak_days": curr_streak,
        "best_streak_days": best_streak,
        "most_missed_slot": most_missed_slot,
        "daily": [
            {
                "date": d_iso,
                "taken": b["taken"],
                "total": b["total"],
                "percent": round(100.0 * b["taken"] / b["total"], 1) if b["total"] else 100.0,
            }
            for d_iso, b in sorted(daily_stats.items())
        ],
        "per_medicine": [
            {
                "name": m_name,
                "taken": b["taken"],
                "total": b["total"],
                "percent": round(100.0 * b["taken"] / b["total"], 1) if b["total"] else 100.0,
            }
            for m_name, b in sorted(med_stats.items())
        ],
    }


def get_refills_and_followups(
    db: Session, patient: Patient, threshold_days: int = 3
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    today_d = patient_now(patient).date()
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(Prescription.patient_id == patient.id, Medicine.paused.is_(False))
    ).all()
    refills = []
    for m in meds:
        if not m.duration_days:
            continue
        end = date.fromisoformat(m.start_date) + timedelta(days=m.duration_days)
        left = (end - today_d).days
        if 0 <= left <= threshold_days:
            per_day = max(len([t for t in (m.times_csv or "").split(",") if t.strip()]), 1)
            taken_cnt = len(
                db.scalars(
                    select(DoseEvent).where(DoseEvent.medicine_id == m.id, DoseEvent.status == "taken")
                ).all()
            )
            planned_total = m.duration_days * per_day
            remaining = max(planned_total - taken_cnt, 0)
            refills.append(
                {
                    "med_id": m.id,
                    "name": m.name,
                    "dose": m.dose,
                    "days_left": left,
                    "ends_on": end.isoformat(),
                    "pills_remaining_estimate": remaining,
                }
            )

    rxs = db.scalars(
        select(Prescription)
        .where(Prescription.patient_id == patient.id)
        .order_by(Prescription.id.desc())
    ).all()
    followups = []
    for r in rxs:
        if r.followup_days:
            norm = extractor.normalize_date(r.rx_date or "")
            start = date.fromisoformat(norm) if norm else today_d
            due = start + timedelta(days=r.followup_days)
            followups.append(
                {
                    "prescription_id": r.id,
                    "doctor": r.doctor or "Doctor",
                    "due_on": due.isoformat(),
                    "days_left": (due - today_d).days,
                }
            )
    appts = db.scalars(
        select(Appointment).where(Appointment.patient_id == patient.id).order_by(Appointment.due_on)
    ).all()
    for a in appts:
        due = date.fromisoformat(a.due_on)
        followups.append(
            {
                "prescription_id": 100000 + a.id,
                "doctor": a.doctor,
                "due_on": a.due_on,
                "days_left": (due - today_d).days,
            }
        )
    return refills, followups


def export_patient_csv(db: Session, patient: Patient) -> str:
    rows = db.execute(
        select(DoseEvent, Medicine, Prescription)
        .join(Medicine, DoseEvent.medicine_id == Medicine.id)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(DoseEvent.patient_id == patient.id)
        .order_by(DoseEvent.scheduled_date.desc(), DoseEvent.scheduled_time.desc())
    ).all()
    out = io.StringIO()
    fields = [
        "patient_id",
        "patient_name",
        "medicine_name",
        "dose",
        "scheduled_date",
        "scheduled_time",
        "status",
        "acted_at",
        "skip_reason",
    ]
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for ev, med, _rx in rows:
        writer.writerow(
            {
                "patient_id": patient.id,
                "patient_name": patient.name,
                "medicine_name": med.name,
                "dose": med.dose,
                "scheduled_date": ev.scheduled_date,
                "scheduled_time": ev.scheduled_time,
                "status": ev.status,
                "acted_at": ev.acted_at.isoformat() if ev.acted_at else "",
                "skip_reason": ev.skip_reason or "",
            }
        )
    return out.getvalue()


def export_patient_json(db: Session, patient: Patient) -> str:
    rxs = db.scalars(select(Prescription).where(Prescription.patient_id == patient.id)).all()
    events = db.scalars(select(DoseEvent).where(DoseEvent.patient_id == patient.id)).all()
    payload = {
        "disclaimer": "SwasthSaathi organises your records and reminders. It does not give medical advice.",
        "patient": {
            "id": patient.id,
            "name": patient.name,
            "age": patient.age,
            "timezone": patient.timezone,
        },
        "prescriptions": [
            {
                "id": r.id,
                "doctor": r.doctor,
                "rx_date": r.rx_date,
                "followup_days": r.followup_days,
                "medicines": [
                    {
                        "name": m.name,
                        "dose": m.dose,
                        "times": [t for t in m.times_csv.split(",") if t],
                        "food": m.food,
                        "duration_days": m.duration_days,
                        "start_date": m.start_date,
                    }
                    for m in r.medicines
                ],
            }
            for r in rxs
        ],
        "dose_events": [
            {
                "medicine_id": e.medicine_id,
                "date": e.scheduled_date,
                "time": e.scheduled_time,
                "status": e.status,
                "acted_at": e.acted_at.isoformat() if e.acted_at else None,
            }
            for e in events
        ],
    }
    return json.dumps(payload, indent=2)


def export_patient_pdf_bytes(db: Session, patient: Patient) -> bytes:
    """Generate a non-diagnostic summary PDF using ReportLab."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 48
    c.setFont("Helvetica-Bold", 16)
    c.drawString(48, y, f"SwasthSaathi Health Record Summary — {patient.name}")
    y -= 20
    c.setFont("Helvetica", 10)
    c.drawString(48, y, f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  |  Timezone: {patient.timezone}")
    y -= 16
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(
        48,
        y,
        "Disclaimer: SwasthSaathi organises your records and reminders. It does not give medical advice.",
    )
    y -= 28

    adh = get_adherence_summary(db, patient, 30)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, y, f"30-Day Adherence: {adh['adherence_percent']}% (Taken {adh['taken_count']} / {adh['total_due']})")
    y -= 24

    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, y, "Recorded Medicines:")
    y -= 18
    c.setFont("Helvetica", 10)
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Medicine.prescription_id == Prescription.id)
        .where(Prescription.patient_id == patient.id)
    ).all()
    if not meds:
        c.drawString(60, y, "No medicines recorded yet.")
        y -= 16
    for m in meds:
        if y < 72:
            c.showPage()
            y = height - 48
            c.setFont("Helvetica", 10)
        c.drawString(
            60,
            y,
            f"- {m.name} {m.dose} | Times: {m.times_csv} | {m.food} | Duration: {m.duration_days or '-'} days",
        )
        y -= 15

    # Missed doses (last 30 days)
    y -= 10
    if y < 90:
        c.showPage()
        y = height - 48
    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, y, "Recent Missed Doses (last 30 days):")
    y -= 16
    c.setFont("Helvetica", 10)
    missed_rows = db.execute(
        select(DoseEvent, Medicine)
        .join(Medicine, DoseEvent.medicine_id == Medicine.id)
        .where(DoseEvent.patient_id == patient.id, DoseEvent.status == "missed")
        .order_by(DoseEvent.scheduled_date.desc(), DoseEvent.scheduled_time.desc())
        .limit(12)
    ).all()
    if not missed_rows:
        c.drawString(60, y, "None recorded.")
        y -= 15
    for ev, med in missed_rows:
        if y < 72:
            c.showPage()
            y = height - 48
            c.setFont("Helvetica", 10)
        c.drawString(60, y, f"- {ev.scheduled_date} {ev.scheduled_time}: {med.name} {med.dose}")
        y -= 14

    # Recent Vitals (self-entered, non-diagnostic)
    y -= 10
    if y < 90:
        c.showPage()
        y = height - 48
    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, y, "Recent Self-Entered Vitals (non-diagnostic):")
    y -= 16
    c.setFont("Helvetica", 10)
    vitals = db.scalars(
        select(Vital).where(Vital.patient_id == patient.id).order_by(Vital.recorded_at.desc()).limit(10)
    ).all()
    if not vitals:
        c.drawString(60, y, "No vitals logged.")
        y -= 15
    for v in vitals:
        if y < 72:
            c.showPage()
            y = height - 48
            c.setFont("Helvetica", 10)
        val_str = f"{v.value_primary:g}" + (f"/{v.value_secondary:g}" if v.value_secondary is not None else "")
        c.drawString(
            60,
            y,
            f"- {v.recorded_at.strftime('%Y-%m-%d %H:%M')} | {v.vital_type}: {val_str} {v.unit} {v.context}",
        )
        y -= 14

    c.save()
    return buf.getvalue()
