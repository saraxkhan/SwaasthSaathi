"""Email reminders to family members. Dry-run by default (writes to outbox.log, sends nothing).

To send real email set SS_SMTP_HOST, SS_SMTP_PORT, SS_SMTP_USER, SS_SMTP_PASS and call with dry_run=False.
"""
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage

import db
import reminders


def build_message(patient_name, schedule, refills):
    missed = [d for d in schedule if d["status"] == "missed"]
    lines = []
    if missed:
        lines.append(f"{patient_name} has not marked these doses as taken today:")
        lines += [f"  - {d['time']}  {d['name']} {d['dose']}" for d in missed]
    if refills:
        lines.append("Medicines running out soon:")
        lines += [f"  - {a['name']} ends on {a['ends_on']} ({a['days_left']} day(s) left)" for a in refills]
    if not lines:
        return None
    lines.append("\nSent by SwasthSaathi. This is a reminder only, not medical advice.")
    return "\n".join(lines)


def send_email(to, subject, body, dry_run=True, outbox="outbox.log"):
    if dry_run:
        with open(outbox, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] TO {to} | {subject}\n{body}\n---\n")
        return True
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = os.environ["SS_SMTP_USER"], to, subject
    msg.set_content(body)
    with smtplib.SMTP(os.environ["SS_SMTP_HOST"], int(os.environ.get("SS_SMTP_PORT", "587"))) as s:
        s.starttls()
        s.login(os.environ["SS_SMTP_USER"], os.environ["SS_SMTP_PASS"])
        s.send_message(msg)
    return True


def notify_family(con, patient_id, now=None, dry_run=True, outbox="outbox.log"):
    """Email every family member that has an '@' contact; returns the list of recipients."""
    now = now or datetime.now()
    patient = con.execute("SELECT * FROM patients WHERE patient_id=?", (patient_id,)).fetchone()
    body = build_message(patient["name"], reminders.todays_schedule(con, patient_id, now),
                         reminders.refill_alerts(con, patient_id, now))
    if body is None:
        return []
    sent = []
    for m in con.execute("SELECT * FROM family_members WHERE patient_id=?", (patient_id,)):
        if m["contact"] and "@" in m["contact"]:
            send_email(m["contact"], f"SwasthSaathi update for {patient['name']}", body, dry_run, outbox)
            sent.append(m["contact"])
    return sent
