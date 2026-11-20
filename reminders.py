"""Reminder, adherence and refill logic for SwasthSaathi."""
from datetime import date, datetime, timedelta

import db


def todays_schedule(con, patient_id, today=None):
    """All doses for today with taken / pending / missed status."""
    now = today or datetime.now()
    day = now.date().isoformat()
    taken = db.taken_set(con, patient_id, day)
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
            if (m["med_id"], t) in taken:
                status = "taken"
            elif now > due + timedelta(hours=2):
                status = "missed"
            elif now >= due - timedelta(minutes=15):
                status = "due now"
            else:
                status = "upcoming"
            out.append({"med_id": m["med_id"], "name": m["name"], "dose": m["dose"],
                        "time": t, "food": m["food"], "status": status})
    return sorted(out, key=lambda d: d["time"])


def adherence_percent(schedule):
    """Share of doses already due that were taken (missed + taken + due now)."""
    elapsed = [d for d in schedule if d["status"] != "upcoming"]
    if not elapsed:
        return 100.0
    return round(100 * sum(d["status"] == "taken" for d in elapsed) / len(elapsed), 1)


def refill_alerts(con, patient_id, today=None, threshold_days=3):
    """Medicines whose course ends within threshold_days."""
    today = (today or datetime.now()).date()
    alerts = []
    for m in db.medicines_for_patient(con, patient_id):
        if not m["duration_days"]:
            continue
        end = date.fromisoformat(m["start_date"]) + timedelta(days=m["duration_days"])
        left = (end - today).days
        if 0 <= left <= threshold_days:
            alerts.append({"name": m["name"], "days_left": left, "ends_on": end.isoformat()})
    return alerts


def followup_due(con, patient_id, today=None):
    today = (today or datetime.now()).date()
    out = []
    for r in db.timeline(con, patient_id):
        if r["followup_days"]:
            start = date.fromisoformat(r["rx_date"]) if "-" in r["rx_date"] and r["rx_date"][4] == "-" else today
            due = start + timedelta(days=r["followup_days"])
            out.append({"doctor": r["doctor"], "due_on": due.isoformat(),
                        "days_left": (due - today).days})
    return out
