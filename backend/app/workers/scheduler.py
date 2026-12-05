"""APScheduler jobs: escalation reminders (0m, +15m, +60m caregiver), nightly missed materialisation."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import CareLink, Medicine, Patient, Reminder, User
from app.services import push_service, schedule_service

_SCHEDULER: BackgroundScheduler | None = None


def _in_quiet_hours(patient: Patient, local_now: datetime) -> bool:
    if patient.paused_until and local_now <= patient.paused_until:
        return True
    if not patient.quiet_start or not patient.quiet_end:
        return False
    hhmm = local_now.strftime("%H:%M")
    qs, qe = patient.quiet_start, patient.quiet_end
    if qs <= qe:
        return qs <= hhmm <= qe
    return hhmm >= qs or hhmm <= qe


def run_reminder_tick(db: Session, now_utc: datetime | None = None) -> dict[str, int]:
    """Evaluate all patients' schedules and dispatch due escalation notifications."""
    utc_now = now_utc or datetime.now(timezone.utc)
    patients = db.scalars(select(Patient)).all()
    counts = {"level_0": 0, "level_1": 0, "level_2_caregiver": 0}

    for p in patients:
        try:
            tz = ZoneInfo(p.timezone or "Asia/Kolkata")
        except Exception:
            tz = ZoneInfo("Asia/Kolkata")
        local_now = utc_now.astimezone(tz).replace(tzinfo=None)
        if _in_quiet_hours(p, local_now):
            continue

        events = schedule_service.ensure_dose_events_for_date(db, p, local_now.date())
        for ev in events:
            if ev.status in ("taken", "skipped"):
                continue
            if ev.status == "snoozed" and ev.snoozed_until and local_now < ev.snoozed_until:
                continue

            delta_mins = (local_now - ev.scheduled_at).total_seconds() / 60.0
            if delta_mins < 0:
                continue

            # Determine escalation level based on elapsed time past scheduled dose
            target_level = 2 if delta_mins >= 60 else 1 if delta_mins >= 15 else 0
            existing_levels = {
                r.escalation_level
                for r in db.scalars(select(Reminder).where(Reminder.dose_event_id == ev.id)).all()
            }
            if target_level in existing_levels:
                continue

            med = db.get(Medicine, ev.medicine_id)
            med_label = f"{med.name} {med.dose}".strip() if med else "Medicine"

            links = db.scalars(select(CareLink).where(CareLink.patient_id == p.id)).all()
            if target_level in (0, 1):
                title = (
                    f"Medicine reminder for {p.name}"
                    if target_level == 0
                    else f"Follow-up nudge for {p.name}"
                )
                body = f"{ev.scheduled_time}: {med_label}. Reminder only — not medical advice."
                for lk in links:
                    if lk.role == "owner":
                        push_service.send_web_push(db, lk.user_id, title, body, dose_event_id=ev.id)
                db.add(
                    Reminder(
                        patient_id=p.id,
                        dose_event_id=ev.id,
                        channel="web_push",
                        escalation_level=target_level,
                        scheduled_for=local_now,
                        sent_at=local_now,
                        status="sent",
                    )
                )
                counts[f"level_{target_level}"] += 1
            elif target_level == 2:
                email_notifier = push_service.EmailNotifier()
                for lk in links:
                    if lk.role == "caregiver":
                        u = db.get(User, lk.user_id)
                        label = med_label if lk.share_medicine_names else "scheduled medicine"
                        msg = (
                            f"{p.name} has not confirmed the {ev.scheduled_time} dose ({label}).\n"
                            "Sent by SwasthSaathi. This is a reminder only, not medical advice."
                        )
                        push_service.send_web_push(
                            db, lk.user_id, f"Caregiver alert: {p.name}", msg, dose_event_id=None, url="/family"
                        )
                        if u and u.email:
                            email_notifier.send(u.email, f"SwasthSaathi reminder update: {p.name}", msg)
                db.add(
                    Reminder(
                        patient_id=p.id,
                        dose_event_id=ev.id,
                        channel="caregiver",
                        escalation_level=2,
                        scheduled_for=local_now,
                        sent_at=local_now,
                        status="sent",
                    )
                )
                counts["level_2_caregiver"] += 1
    db.commit()
    return counts


def run_nightly_missed_job(db: Session, now_utc: datetime | None = None) -> int:
    """Persist explicit 'missed' status for unconfirmed past DoseEvents (>2h past due)."""
    utc_now = now_utc or datetime.now(timezone.utc)
    patients = db.scalars(select(Patient)).all()
    marked = 0
    for p in patients:
        try:
            tz = ZoneInfo(p.timezone or "Asia/Kolkata")
        except Exception:
            tz = ZoneInfo("Asia/Kolkata")
        local_now = utc_now.astimezone(tz).replace(tzinfo=None)
        yesterday = local_now.date() - timedelta(days=1)
        events = schedule_service.ensure_dose_events_for_date(db, p, yesterday)
        for ev in events:
            if ev.status in ("scheduled", "snoozed") and local_now > ev.scheduled_at + timedelta(hours=2):
                ev.status = "missed"
                marked += 1
    db.commit()
    return marked


def run_caregiver_digest(
    db: Session, period: str = "daily", now_utc: datetime | None = None
) -> int:
    """Send daily evening or weekly adherence digest to opted-in caregivers."""
    utc_now = now_utc or datetime.now(timezone.utc)
    patients = db.scalars(select(Patient)).all()
    email_notifier = push_service.EmailNotifier()
    sent = 0
    range_days = 7 if period == "weekly" else 1
    for p in patients:
        try:
            tz = ZoneInfo(p.timezone or "Asia/Kolkata")
        except Exception:
            tz = ZoneInfo("Asia/Kolkata")
        local_now = utc_now.astimezone(tz).replace(tzinfo=None)
        summary = schedule_service.get_adherence_summary(db, p, range_days=range_days)
        refills, followups = schedule_service.get_refills_and_followups(db, p)
        links = db.scalars(select(CareLink).where(CareLink.patient_id == p.id)).all()
        for lk in links:
            if lk.role != "caregiver":
                continue
            u = db.get(User, lk.user_id)
            if not u or not u.email:
                continue
            lines = [
                f"SwasthSaathi {period} adherence digest for {p.name} ({local_now.date().isoformat()}):",
                f"- Adherence: {summary['adherence_percent']}% (Taken {summary['taken_count']}/{summary['total_due']}, Missed {summary['missed_count']})",
            ]
            if lk.share_medicine_names and refills:
                lines.append(
                    "- Refills due soon: "
                    + ", ".join(f"{r['name']} ({r['days_left']}d)" for r in refills)
                )
            if followups:
                lines.append(
                    "- Upcoming follow-up: "
                    + ", ".join(f"{f['doctor']} on {f['due_on']}" for f in followups[:2])
                )
            lines.append("\nReminder aid only — SwasthSaathi does not give medical advice.")
            email_notifier.send(
                u.email,
                f"SwasthSaathi {period} digest: {p.name}",
                "\n".join(lines),
            )
            sent += 1
    return sent


def _tick_job() -> None:
    db = SessionLocal()
    try:
        run_reminder_tick(db)
    finally:
        db.close()


def _nightly_job() -> None:
    db = SessionLocal()
    try:
        run_nightly_missed_job(db)
    finally:
        db.close()


def _daily_digest_job() -> None:
    db = SessionLocal()
    try:
        run_caregiver_digest(db, period="daily")
    finally:
        db.close()


def _weekly_digest_job() -> None:
    db = SessionLocal()
    try:
        run_caregiver_digest(db, period="weekly")
    finally:
        db.close()


def start_scheduler() -> None:
    global _SCHEDULER
    if _SCHEDULER is not None:
        return
    sched = BackgroundScheduler(daemon=True)
    sched.add_job(_tick_job, "interval", minutes=5, id="ss_reminder_tick", replace_existing=True)
    sched.add_job(_nightly_job, "cron", hour=0, minute=10, id="ss_nightly_missed", replace_existing=True)
    sched.add_job(_daily_digest_job, "cron", hour=20, minute=30, id="ss_daily_digest", replace_existing=True)
    sched.add_job(
        _weekly_digest_job,
        "cron",
        day_of_week="sun",
        hour=9,
        minute=0,
        id="ss_weekly_digest",
        replace_existing=True,
    )
    sched.start()
    _SCHEDULER = sched


def stop_scheduler() -> None:
    global _SCHEDULER
    if _SCHEDULER is not None:
        _SCHEDULER.shutdown(wait=False)
        _SCHEDULER = None
