"""Phase 9 tests: sandboxed /auth/demo endpoint and non-medical demo flow."""
import pytest


@pytest.mark.asyncio
async def test_demo_mode_sandbox(anon_client):
    r1 = await anon_client.post("/api/v1/auth/demo")
    assert r1.status_code == 200
    body = r1.json()
    assert body["user"]["is_demo"] is True
    pid = body["patient_id"]
    anon_client.headers["X-CSRF-Token"] = body["csrf_token"]

    # Repeated demo call is idempotent and returns same patient
    r2 = await anon_client.post("/api/v1/auth/demo")
    assert r2.status_code == 200 and r2.json()["patient_id"] == pid

    # Today's schedule has Ramesh Kumar's seeded medicines
    rt = await anon_client.get(f"/api/v1/patients/{pid}/today")
    assert rt.status_code == 200
    doses = rt.json()["doses"]
    assert len(doses) >= 4
    assert any(d["status"] == "taken" for d in doses)
    assert "does not give medical advice" in rt.json()["disclaimer"].lower()
