"""Phase 5 tests: scheduler escalations, frozen time, quiet hours, nightly missed, digest, push, ICS, WhatsApp, offline idempotency."""
from datetime import datetime, timedelta, timezone

import pytest
from app.models import CareLink, DoseEvent, Medicine, Patient, Prescription, Reminder, User
from app.services import push_service
from app.workers.scheduler import run_caregiver_digest, run_nightly_missed_job, run_reminder_tick


def test_scheduler_escalations_quiet_hours_digest_and_nightly_missed(isolated_db, monkeypatch):
    _app, session_cls, _upload_dir = isolated_db
    db = session_cls()
    try:
        owner = User(email="own5@example.com", full_name="Owner 5", is_active=True)
        cg = User(email="cg5@example.com", full_name="Caregiver 5", is_active=True)
        db.add_all([owner, cg])
        db.flush()

        p = Patient(name="Ramesh", age=62, timezone="Asia/Kolkata")
        db.add(p)
        db.flush()
        db.add_all(
            [
                CareLink(user_id=owner.id, patient_id=p.id, role="owner"),
                CareLink(user_id=cg.id, patient_id=p.id, role="caregiver", share_medicine_names=True),
            ]
        )
        rx = Prescription(patient_id=p.id, doctor="Dr. Verma", rx_date="2026-11-10", followup_days=14)
        db.add(rx)
        db.flush()
        med = Medicine(
            prescription_id=rx.id,
            name="Metformin",
            dose="500 mg",
            times_csv="08:00",
            food="after food",
            duration_days=30,
            start_date="2026-11-10",
        )
        db.add(med)
        db.commit()

        # 08:00 IST == 02:30 UTC
        t0 = datetime(2026, 11, 12, 2, 32, tzinfo=timezone.utc)
        c0 = run_reminder_tick(db, now_utc=t0)
        assert c0["level_0"] == 1 and c0["level_1"] == 0

        # +20 min -> level 1 nudge
        c1 = run_reminder_tick(db, now_utc=t0 + timedelta(minutes=20))
        assert c1["level_1"] == 1

        # +65 min -> level 2 caregiver alert (uses outbox dry-run)
        sent_emails = []
        monkeypatch.setattr(
            push_service.EmailNotifier,
            "send",
            lambda self, target, title, body, metadata=None: sent_emails.append((target, title)) or True,
        )
        c2 = run_reminder_tick(db, now_utc=t0 + timedelta(minutes=65))
        assert c2["level_2_caregiver"] == 1
        assert len(sent_emails) == 1 and sent_emails[0][0] == "cg5@example.com"

        # Quiet hours suppresses reminders
        p.quiet_start, p.quiet_end = "00:00", "23:59"
        db.commit()
        rems_before = db.query(Reminder).count()
        run_reminder_tick(db, now_utc=t0 + timedelta(minutes=90))
        assert db.query(Reminder).count() == rems_before

        # Digest
        assert run_caregiver_digest(db, period="daily", now_utc=t0 + timedelta(hours=12)) == 1
        assert run_caregiver_digest(db, period="weekly", now_utc=t0 + timedelta(hours=12)) == 1

        # Nightly missed job marks previous day's (2026-11-12 IST) unconfirmed dose as missed
        marked = run_nightly_missed_job(db, now_utc=datetime(2026, 11, 13, 0, 10, tzinfo=timezone.utc))
        assert marked >= 1
        ev = db.query(DoseEvent).filter(DoseEvent.scheduled_date == "2026-11-12").first()
        assert ev is not None and ev.status == "missed"
    finally:
        db.close()


@pytest.mark.asyncio
async def test_push_subscribe_ics_whatsapp_and_offline_idempotency(client):
    pid = (await client.post("/api/v1/patients", json={"name": "Push Patient", "age": 66})).json()["id"]
    sample_rx = await client.post(
        "/api/v1/patients",
        json={"name": "Unused"},
    )
    assert sample_rx.status_code == 201

    # VAPID key check & push subscribe / unsubscribe
    rv = await client.get("/api/v1/push/vapid-public-key")
    assert rv.status_code == 200
    r_sub = await client.post(
        "/api/v1/push/subscribe",
        json={"endpoint": "https://push.example/sub/1", "p256dh": "k1", "auth": "a1", "patient_id": pid},
    )
    assert r_sub.status_code == 201
    r_unsub = await client.request(
        "DELETE", "/api/v1/push/unsubscribe", json={"endpoint": "https://push.example/sub/1"}
    )
    assert r_unsub.status_code == 204

    # Scan & confirm a prescription to test .ics, nudge, whatsapp, and earliest-taken wins
    from pathlib import Path
    repo_root = Path(__file__).resolve().parents[2]
    scan = (
        await client.post(
            "/api/v1/scans",
            data={"patient_id": str(pid), "mode": "rules"},
            files={"file": ("rx.png", (repo_root / "sample_rx.png").read_bytes(), "image/png")},
        )
    ).json()
    await client.post(
        f"/api/v1/scans/{scan['id']}/confirm",
        json={"doctor": "Dr. Anil Verma", "rx_date": "2026-11-12", "followup_days": 14, "medicines": scan["medicines"]},
    )

    r_ics = await client.get(f"/api/v1/patients/{pid}/calendar.ics")
    assert r_ics.status_code == 200
    assert "BEGIN:VCALENDAR" in r_ics.text and "BEGIN:VEVENT" in r_ics.text

    r_wa = await client.get(f"/api/v1/patients/{pid}/whatsapp-summary?phone=+919876543210")
    assert r_wa.status_code == 200 and "https://wa.me/919876543210?text=" in r_wa.json()["whatsapp_url"]

    r_nudge = await client.post(f"/api/v1/patients/{pid}/nudge", json={"message": "Time for tablet"})
    assert r_nudge.status_code == 200

    # Offline idempotency: earliest "taken" beats later offline skip
    dose_id = (await client.get(f"/api/v1/patients/{pid}/today")).json()["doses"][0]["dose_event_id"]
    await client.post(
        f"/api/v1/doses/{dose_id}/take",
        json={"client_event_id": "off-1", "acted_at": "2026-11-14T08:02:00"},
    )
    r_skip = await client.post(
        f"/api/v1/doses/{dose_id}/skip",
        json={"client_event_id": "off-2", "reason": "late sync", "acted_at": "2026-11-14T08:05:00"},
    )
    assert r_skip.status_code == 200 and r_skip.json()["status"] == "taken"
