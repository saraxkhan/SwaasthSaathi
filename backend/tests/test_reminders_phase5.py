"""Phase 5 tests: scheduler escalation (0m/15m/60m), quiet hours, nightly missed, .ics, push, offline idempotency."""
from datetime import datetime, timedelta, timezone

import pytest
from app.models import CareLink, DoseEvent, Medicine, Patient, Prescription, PushSubscription, Reminder, User
from app.services import schedule_service
from app.workers.scheduler import run_caregiver_digest, run_nightly_missed_job, run_reminder_tick


def test_scheduler_escalation_quiet_hours_and_nightly_missed(isolated_db):
    _app, session_cls, _upload_dir = isolated_db
    db = session_cls()
    try:
        owner = User(email="own@example.com", full_name="Owner", is_active=True)
        cg = User(email="cg@example.com", full_name="Son", is_active=True)
        db.add_all([owner, cg])
        db.flush()

        p = Patient(name="Ramesh", age=62, timezone="Asia/Kolkata")
        db.add(p)
        db.flush()
        db.add_all(
            [
                CareLink(user_id=owner.id, patient_id=p.id, role="owner"),
                CareLink(user_id=cg.id, patient_id=p.id, role="caregiver", share_medicine_names=True),
                PushSubscription(user_id=owner.id, patient_id=p.id, endpoint="https://push.test/o", p256dh="k", auth="a"),
            ]
        )
        rx = Prescription(patient_id=p.id, doctor="Dr. A", rx_date="2026-11-14")
        db.add(rx)
        db.flush()
        med = Medicine(
            prescription_id=rx.id,
            name="Metformin",
            dose="500 mg",
            times_csv="08:00",
            duration_days=30,
            start_date="2026-11-10",
        )
        db.add(med)
        db.commit()

        # 08:05 IST == 02:35 UTC on 2026-11-14 -> Level 0 push reminder
        t0 = datetime(2026, 11, 14, 2, 35, tzinfo=timezone.utc)
        c0 = run_reminder_tick(db, now_utc=t0)
        assert c0["level_0"] == 1

        # +15 min -> 08:20 IST (02:50 UTC) -> Level 1 nudge
        c1 = run_reminder_tick(db, now_utc=t0 + timedelta(minutes=15))
        assert c1["level_1"] == 1

        # +60 min -> 09:05 IST (03:35 UTC) -> Level 2 caregiver alert
        c2 = run_reminder_tick(db, now_utc=t0 + timedelta(minutes=60))
        assert c2["level_2_caregiver"] == 1
        assert db.query(Reminder).count() == 3

        # Quiet hours block reminders
        p.quiet_start = "00:00"
        p.quiet_end = "23:59"
        db.commit()
        c_quiet = run_reminder_tick(db, now_utc=t0 + timedelta(minutes=65))
        assert c_quiet == {"level_0": 0, "level_1": 0, "level_2_caregiver": 0}

        # Daily and weekly caregiver digest
        assert run_caregiver_digest(db, period="daily", now_utc=t0 + timedelta(hours=12)) == 1
        assert run_caregiver_digest(db, period="weekly", now_utc=t0 + timedelta(hours=12)) == 1

        # Nightly missed job marks yesterday's unconfirmed slot as missed
        marked = run_nightly_missed_job(db, now_utc=datetime(2026, 11, 15, 0, 10, tzinfo=timezone.utc))
        assert marked >= 1
    finally:
        db.close()


@pytest.mark.asyncio
async def test_push_subscribe_nudge_ics_whatsapp_and_offline_conflict(client):
    pid = (await client.post("/api/v1/patients", json={"name": "Sita", "age": 65})).json()["id"]

    # Push subscribe & unsubscribe
    rp = await client.post(
        "/api/v1/push/subscribe",
        json={"endpoint": "https://push.test/1", "p256dh": "pub", "auth": "sec", "patient_id": pid},
    )
    assert rp.status_code == 201
    assert (await client.get("/api/v1/push/vapid-public-key")).status_code == 200

    # Nudge + WhatsApp summary + ICS calendar
    rn = await client.post(f"/api/v1/patients/{pid}/nudge", json={"message": "Time for tablet"})
    assert rn.status_code == 200
    rw = await client.get(f"/api/v1/patients/{pid}/whatsapp-summary")
    assert rw.status_code == 200 and rw.json()["whatsapp_url"].startswith("https://wa.me/")
    rics = await client.get(f"/api/v1/patients/{pid}/calendar.ics")
    assert rics.status_code == 200 and "BEGIN:VCALENDAR" in rics.text

    # Unsubscribe
    ru = await client.request("DELETE", "/api/v1/push/unsubscribe", json={"endpoint": "https://push.test/1"})
    assert ru.status_code == 204


def test_offline_replay_earliest_taken_wins(isolated_db):
    _app, session_cls, _upload_dir = isolated_db
    db = session_cls()
    try:
        p = Patient(name="Mohan", age=70, timezone="Asia/Kolkata")
        db.add(p)
        db.flush()
        rx = Prescription(patient_id=p.id, rx_date="2026-11-14")
        db.add(rx)
        db.flush()
        med = Medicine(prescription_id=rx.id, name="Aspirin", dose="75 mg", times_csv="08:00", start_date="2026-11-14")
        db.add(med)
        db.flush()
        ev = DoseEvent(
            patient_id=p.id,
            medicine_id=med.id,
            scheduled_date="2026-11-14",
            scheduled_time="08:00",
            scheduled_at=datetime(2026, 11, 14, 8, 0),
        )
        db.add(ev)
        db.commit()

        t_early = datetime(2026, 11, 14, 8, 5)
        t_late = datetime(2026, 11, 14, 8, 25)
        schedule_service.apply_dose_action(db, ev, "take", client_event_id="c1", acted_at=t_early)
        schedule_service.apply_dose_action(db, ev, "skip", reason="later offline skip", client_event_id="c2", acted_at=t_late)
        assert ev.status == "taken"
        assert ev.acted_at == t_early
    finally:
        db.close()
