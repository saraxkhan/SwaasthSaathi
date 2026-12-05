"""Reminder, adherence and refill logic for SwasthSaathi."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import db
from extractor import normalize_date


def patient_now(con, patient_id, now=None):
    """Return naive wall-clock datetime in the patient's configured IANA timezone."""
    if now is not None:
        return now
    p = db.get_patient(con, patient_id)
    tz_name = (p["timezone"] if p and p["timezone"] else None) or db.DEFAULT_TZ
    return datetime.now(ZoneInfo(tz_name)).replace(tzinfo=None)


def todays_schedule(con, patient_id, today=None):
    """All doses for today with taken / skipped / snoozed / due now / upcoming / missed status."""
    now = patient_now(con, patient_id, today)
    day = now.date().isoformat()
    statuses = db.dose_statuses(con, patient_id, day)
    out = []
    for m in db.medicines_for_patient(con, patient_id):
        if not m["times"]:
            continue
        start = date.fromisoformat(m["start_date"])
        end = start + timedelta(days=m["duration_days"] or 3650)
        if not (start <= now.date() < end):
            continue
        for t in m["times"].split(","):
            due = datetime.fromisoformat(f"{day}T{t}")
            logged = statuses.get((m["med_id"], t))
            if logged and logged["status"] == "taken":
                status = "taken"
            elif logged and logged["status"] == "skipped":
                status = "skipped"
            elif logged and logged["status"] == "snoozed":
                until = logged.get("snoozed_until") or ""
                if until and now <= datetime.fromisoformat(until):
                    status = "snoozed"
                elif now > due + timedelta(hours=2):
                    status = "missed"
                else:
                    status = "due now"
            elif now > due + timedelta(hours=2):
                status = "missed"
            elif now >= due - timedelta(minutes=15):
                status = "due now"
            else:
                status = "upcoming"
            out.append(
                {
                    "med_id": m["med_id"],
                    "name": m["name"],
                    "dose": m["dose"],
                    "time": t,
                    "food": m["food"],
                    "status": status,
                }
            )
    return sorted(out, key=lambda d: d["time"])


def adherence_percent(schedule):
    """Share of doses already due that were taken (missed + taken + due now + skipped)."""
    elapsed = [d for d in schedule if d["status"] != "upcoming"]
    if not elapsed:
        return 100.0
    return round(100 * sum(d["status"] == "taken" for d in elapsed) / len(elapsed), 1)


def refill_alerts(con, patient_id, today=None, threshold_days=3):
    """Medicines whose course ends within threshold_days."""
    today_d = (today or patient_now(con, patient_id)).date()
    alerts = []
    for m in db.medicines_for_patient(con, patient_id):
        if not m["duration_days"]:
            continue
        end = date.fromisoformat(m["start_date"]) + timedelta(days=m["duration_days"])
        left = (end - today_d).days
        if 0 <= left <= threshold_days:
            alerts.append({"name": m["name"], "days_left": left, "ends_on": end.isoformat()})
    return alerts


def followup_due(con, patient_id, today=None):
    today_d = (today or patient_now(con, patient_id)).date()
    out = []
    for r in db.timeline(con, patient_id):
        if r["followup_days"]:
            norm = normalize_date(r["rx_date"] or "")
            start = date.fromisoformat(norm) if norm else today_d
            due = start + timedelta(days=r["followup_days"])
            out.append({"doctor": r["doctor"], "due_on": due.isoformat(), "days_left": (due - today_d).days})
    return out
