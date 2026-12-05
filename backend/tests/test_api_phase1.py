"""Async API integration tests for Phase 1 endpoints."""
import io
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.asyncio
async def test_health_and_version(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "does not give medical advice" in body["disclaimer"]

    rv = await client.get("/api/v1/version")
    assert rv.status_code == 200
    assert rv.json()["version"] == "1.0.0"

    rr = await client.get("/api/v1/ready")
    assert rr.status_code == 200


@pytest.mark.asyncio
async def test_patient_crud_scan_confirm_doses_and_exports(client, isolated_db):
    _app, _session_cls, upload_dir = isolated_db

    # 1. Create & update patient
    r = await client.post(
        "/api/v1/patients",
        json={"name": "Ramesh Kumar", "age": 62, "timezone": "Asia/Kolkata"},
    )
    assert r.status_code == 201
    pid = r.json()["id"]

    r_up = await client.patch(f"/api/v1/patients/{pid}", json={"age": 63})
    assert r_up.status_code == 200
    assert r_up.json()["age"] == 63

    # 2. Invalid image MIME rejected
    r_bad = await client.post(
        "/api/v1/scans",
        data={"patient_id": str(pid), "mode": "rules"},
        files={"file": ("evil.png", b"not-a-real-image", "image/png")},
    )
    assert r_bad.status_code == 400

    # 3. Upload real sample_rx.png with EXIF metadata -> verify EXIF stripped + medicines extracted
    sample_path = REPO_ROOT / "sample_rx.png"
    img = Image.open(sample_path)
    exif = img.getexif()
    exif[0x010F] = "FakeCameraGPS"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    buf.seek(0)

    r_scan = await client.post(
        "/api/v1/scans",
        data={"patient_id": str(pid), "mode": "rules"},
        files={"file": ("rx.jpg", buf.read(), "image/jpeg")},
    )
    assert r_scan.status_code == 202
    scan = r_scan.json()
    assert scan["status"] == "ready"
    assert len(scan["medicines"]) == 4

    # Check uploaded image has EXIF stripped
    stored_files = list((upload_dir / "scans").glob("*.png"))
    assert len(stored_files) == 1
    assert not Image.open(stored_files[0]).getexif()

    # Poll GET /scans/{id}
    r_poll = await client.get(f"/api/v1/scans/{scan['id']}")
    assert r_poll.status_code == 200

    # 4. Human-in-the-loop confirm (edit first medicine dose, default deletes original image)
    meds_payload = scan["medicines"]
    meds_payload[0]["dose"] = "850 mg"
    r_conf = await client.post(
        f"/api/v1/scans/{scan['id']}/confirm",
        json={
            "doctor": scan["doctor"] or "Dr. Anil Verma",
            "rx_date": scan["rx_date"] or "2026-11-12",
            "followup_days": 14,
            "keep_image": False,
            "medicines": meds_payload,
        },
    )
    assert r_conf.status_code == 201
    rx = r_conf.json()
    assert rx["medicines"][0]["dose"] == "850 mg"
    # Image deleted after confirm by default
    assert list((upload_dir / "scans").glob("*.png")) == []

    # 5. Today schedule, dose actions (take / skip / snooze / undo), adherence & risk
    r_today = await client.get(f"/api/v1/patients/{pid}/today")
    assert r_today.status_code == 200
    today_body = r_today.json()
    assert len(today_body["doses"]) >= 4
    dose_id = today_body["doses"][0]["dose_event_id"]

    # Idempotent take
    rt1 = await client.post(f"/api/v1/doses/{dose_id}/take", json={"client_event_id": "evt-1"})
    assert rt1.status_code == 200 and rt1.json()["status"] == "taken"
    rt2 = await client.post(f"/api/v1/doses/{dose_id}/take", json={"client_event_id": "evt-1"})
    assert rt2.status_code == 200 and rt2.json()["status"] == "taken"

    # Undo -> snooze -> skip
    assert (await client.post(f"/api/v1/doses/{dose_id}/undo")).json()["status"] == "scheduled"
    assert (await client.post(f"/api/v1/doses/{dose_id}/snooze", json={"snooze_minutes": 15})).json()["status"] == "snoozed"
    assert (await client.post(f"/api/v1/doses/{dose_id}/skip", json={"reason": "ran out"})).json()["status"] == "skipped"

    # Patch medicine
    med_id = rx["medicines"][0]["id"]
    rm = await client.patch(f"/api/v1/medicines/{med_id}", json={"notes": "take with water"})
    assert rm.status_code == 200 and rm.json()["notes"] == "take with water"

    # Schedule range, adherence, risk, refills, followups
    assert (await client.get(f"/api/v1/patients/{pid}/schedule")).status_code == 200
    r_adh = await client.get(f"/api/v1/patients/{pid}/adherence?range=7d")
    assert r_adh.status_code == 200 and r_adh.json()["range_days"] == 7
    r_risk = await client.get(f"/api/v1/patients/{pid}/risk")
    assert r_risk.status_code == 200 and "not medical advice" in r_risk.json()["disclaimer"]
    assert (await client.get(f"/api/v1/patients/{pid}/refills")).status_code == 200
    assert len((await client.get(f"/api/v1/patients/{pid}/followups")).json()) == 1

    # Exports: csv, json, pdf
    assert (await client.get(f"/api/v1/patients/{pid}/export?format=csv")).status_code == 200
    assert (await client.get(f"/api/v1/patients/{pid}/export?format=json")).status_code == 200
    r_pdf = await client.get(f"/api/v1/patients/{pid}/export?format=pdf")
    assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF")

    # Account export & full delete
    r_me_exp = await client.get("/api/v1/me/export")
    assert r_me_exp.status_code == 200
    r_del = await client.delete("/api/v1/me")
    assert r_del.status_code == 204


@pytest.mark.asyncio
async def test_patient_delete_medicine_delete_hybrid_scan_and_errors(client):
    r = await client.post("/api/v1/patients", json={"name": "Meera", "age": 55})
    pid = r.json()["id"]
    assert len((await client.get("/api/v1/patients")).json()) == 1
    assert (await client.get(f"/api/v1/patients/{pid}")).status_code == 200
    assert (await client.get("/api/v1/patients/99999")).status_code == 404

    sample_path = REPO_ROOT / "sample_rx.png"
    r_scan = await client.post(
        "/api/v1/scans",
        data={"patient_id": str(pid), "mode": "hybrid"},
        files={"file": ("rx.png", sample_path.read_bytes(), "image/png")},
    )
    assert r_scan.status_code == 202
    scan = r_scan.json()
    assert len(scan["word_boxes"]) > 0

    r_conf = await client.post(
        f"/api/v1/scans/{scan['id']}/confirm",
        json={"doctor": "Dr. Rao", "rx_date": "12/11/2026", "keep_image": True, "medicines": scan["medicines"]},
    )
    assert r_conf.status_code == 201
    med_id = r_conf.json()["medicines"][0]["id"]
    assert len((await client.get(f"/api/v1/patients/{pid}/prescriptions")).json()) == 1

    # Duplicate confirm rejected
    assert (
        await client.post(
            f"/api/v1/scans/{scan['id']}/confirm",
            json={"medicines": scan["medicines"]},
        )
    ).status_code == 409

    assert (await client.delete(f"/api/v1/medicines/{med_id}")).status_code == 204
    assert (await client.delete(f"/api/v1/patients/{pid}")).status_code == 204


def test_migrate_legacy_db(isolated_db, tmp_path_factory=None):
    import tempfile
    from pathlib import Path

    from scripts.migrate_legacy_db import migrate

    import db as legacy_db

    _app, session_cls, _upload_dir = isolated_db
    with tempfile.TemporaryDirectory() as td:
        leg_path = str(Path(td) / "legacy.db")
        con = legacy_db.connect(leg_path)
        pid = legacy_db.add_patient(con, "Legacy Patient", 70, "LP70")
        legacy_db.save_prescription(
            con,
            pid,
            {"doctor": "Dr. Legacy", "date": "12/11/2026", "followup_days": 7, "medicines": [
                {"name": "Metformin", "dose": "500 mg", "times": ["08:00"], "food": "after food", "duration_days": 10}
            ]},
            start="2026-11-12",
        )
        med = legacy_db.medicines_for_patient(con, pid)[0]
        legacy_db.mark_taken(con, med["med_id"], "2026-11-12", "08:00")
        con.close()

        from scripts import migrate_legacy_db

        migrate_legacy_db.SessionLocal = session_cls
        migrate_legacy_db.init_db = lambda: None
        counts = migrate(leg_path)
        assert counts["patients"] == 1
        assert counts["medicines"] == 1
        assert counts["dose_events"] == 1

