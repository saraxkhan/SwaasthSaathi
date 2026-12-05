"""Phase 7 tests: caregiver overview, privacy toggle, activity feed, and self-reported emergency card."""
import httpx
import pytest


@pytest.mark.asyncio
async def test_family_overview_activity_privacy_and_emergency_card(isolated_db):
    app, _session_cls, _upload_dir = isolated_db
    transport = httpx.ASGITransport(app=app)
    async with (
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as owner_c,
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as cg_c,
    ):
        ro = await owner_c.post(
            "/api/v1/auth/signup",
            json={"email": "p7own@example.com", "password": "Password123!", "consent_accepted": True},
        )
        owner_c.headers["X-CSRF-Token"] = ro.json()["csrf_token"]
        pid = (await owner_c.post("/api/v1/patients", json={"name": "Mom", "age": 64})).json()["id"]

        # Update emergency card
        rec = await owner_c.put(
            f"/api/v1/patients/{pid}/emergency-card",
            json={"blood_group": "B+", "allergies": "Penicillin", "emergency_contacts": "Amit +9199999"},
        )
        assert rec.status_code == 200
        assert rec.json()["label"] == "self-reported" and rec.json()["blood_group"] == "B+"

        # Invite caregiver + accept
        rc = await cg_c.post(
            "/api/v1/auth/signup",
            json={"email": "p7cg@example.com", "password": "Password123!", "consent_accepted": True},
        )
        cg_c.headers["X-CSRF-Token"] = rc.json()["csrf_token"]
        inv = (await owner_c.post(f"/api/v1/patients/{pid}/invites", json={"role": "caregiver"})).json()
        await cg_c.post(f"/api/v1/invites/{inv['token']}/accept")

        # Caregiver overview shows on_track
        ov = (await cg_c.get("/api/v1/caregiver/patients")).json()
        assert len(ov) == 1 and ov[0]["status_chip"] == "on_track"

        # Add prescription & take dose, then hide medicine names from caregiver
        from pathlib import Path
        sample = (Path(__file__).resolve().parents[2] / "sample_rx.png").read_bytes()
        scan = (
            await owner_c.post(
                "/api/v1/scans",
                data={"patient_id": str(pid), "mode": "rules"},
                files={"file": ("rx.png", sample, "image/png")},
            )
        ).json()
        await owner_c.post(
            f"/api/v1/scans/{scan['id']}/confirm",
            json={"doctor": "Dr. A", "rx_date": "2026-11-12", "medicines": scan["medicines"]},
        )

        # Hide medicine names for caregiver
        links = (await owner_c.get(f"/api/v1/patients/{pid}/caregivers")).json()
        cg_lk = next(x for x in links if x["role"] == "caregiver")
        await owner_c.patch(
            f"/api/v1/patients/{pid}/caregivers/{cg_lk['link_id']}",
            json={"share_medicine_names": False},
        )
        today_cg = (await cg_c.get(f"/api/v1/patients/{pid}/today")).json()
        assert all(d["name"] == "Scheduled medicine" for d in today_cg["doses"])
        act = (await cg_c.get(f"/api/v1/patients/{pid}/activity")).json()
        assert len(act) >= 1
