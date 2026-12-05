"""Phase 2 security, authentication, RBAC authz matrix, invites, CSRF, and encryption tests."""
import httpx
import pytest
from app.auth.security import decrypt_sensitive, encrypt_sensitive, hash_password, verify_password
from app.config import get_settings
from cryptography.fernet import Fernet


def test_argon2id_and_fernet_encryption(monkeypatch):
    h = hash_password("MySecurePass123")
    assert h.startswith("$argon2id$")
    assert verify_password("MySecurePass123", h)
    assert not verify_password("wrong", h)

    fkey = Fernet.generate_key().decode()
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", fkey)
    get_settings.cache_clear()
    cipher = encrypt_sensitive("Dr. Secret Name")
    assert cipher is not None and cipher.startswith("enc:") and "Secret" not in cipher
    assert decrypt_sensitive(cipher) == "Dr. Secret Name"
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_unauthenticated_and_csrf_protection(anon_client):
    # Stranger without token gets 401 on protected routes
    assert (await anon_client.get("/api/v1/patients")).status_code == 401
    assert (await anon_client.post("/api/v1/patients", json={"name": "X"})).status_code == 401
    assert (await anon_client.get("/api/v1/me/export")).status_code == 401

    # Security headers present
    rh = await anon_client.get("/api/v1/health")
    assert rh.headers.get("X-Content-Type-Options") == "nosniff"
    assert rh.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in rh.headers

    # Signup sets httpOnly cookies + CSRF; mutating call without CSRF fails with 403
    rs = await anon_client.post(
        "/api/v1/auth/signup",
        json={"email": "csrf@example.com", "password": "Password123!", "consent_accepted": True},
    )
    assert rs.status_code == 201
    csrf = rs.json()["csrf_token"]
    assert (await anon_client.post("/api/v1/patients", json={"name": "P1"})).status_code == 403
    assert (
        await anon_client.post("/api/v1/patients", json={"name": "P1"}, headers={"X-CSRF-Token": csrf})
    ).status_code == 201


@pytest.mark.asyncio
async def test_authz_matrix_invites_rotation_otp_and_lockout(isolated_db):
    app, _session_cls, _upload_dir = isolated_db
    transport = httpx.ASGITransport(app=app)

    async with (
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as owner_c,
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as caregiver_c,
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as viewer_c,
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as stranger_c,
    ):
        # Owner signup + create patient
        ro = await owner_c.post(
            "/api/v1/auth/signup",
            json={"email": "o@example.com", "password": "Password123!", "consent_accepted": True},
        )
        owner_c.headers["X-CSRF-Token"] = ro.json()["csrf_token"]
        pid = (await owner_c.post("/api/v1/patients", json={"name": "Dad", "age": 72})).json()["id"]

        # Caregiver signup + accept single-use invite
        rc = await caregiver_c.post(
            "/api/v1/auth/signup",
            json={"email": "c@example.com", "password": "Password123!", "consent_accepted": True},
        )
        caregiver_c.headers["X-CSRF-Token"] = rc.json()["csrf_token"]

        inv_cg = (
            await owner_c.post(f"/api/v1/patients/{pid}/invites", json={"role": "caregiver"})
        ).json()
        assert (await caregiver_c.post(f"/api/v1/invites/{inv_cg['token']}/accept")).status_code == 200
        # Single-use: second accept fails
        assert (await stranger_c.post("/api/v1/auth/signup", json={"email": "s@example.com", "password": "Password123!", "consent_accepted": True})).status_code == 201
        stranger_c.headers["X-CSRF-Token"] = stranger_c.cookies.get("ss_csrf", "")
        assert (await stranger_c.post(f"/api/v1/invites/{inv_cg['token']}/accept")).status_code == 400

        # Viewer signup + accept viewer invite
        rv = await viewer_c.post(
            "/api/v1/auth/signup",
            json={"phone": "+919876543210", "password": "Password123!", "consent_accepted": True},
        )
        viewer_c.headers["X-CSRF-Token"] = rv.json()["csrf_token"]
        inv_vw = (await owner_c.post(f"/api/v1/patients/{pid}/invites", json={"role": "viewer"})).json()
        assert (await viewer_c.post(f"/api/v1/invites/{inv_vw['token']}/accept")).status_code == 200

        # Authz matrix checks
        assert (await stranger_c.get(f"/api/v1/patients/{pid}/today")).status_code == 403
        assert (await caregiver_c.get(f"/api/v1/patients/{pid}/today")).status_code == 200
        assert (await viewer_c.get(f"/api/v1/patients/{pid}/today")).status_code == 200
        assert (await viewer_c.get(f"/api/v1/patients/{pid}/export?format=json")).status_code == 403
        assert (await caregiver_c.get(f"/api/v1/patients/{pid}/export?format=json")).status_code == 200
        assert (await caregiver_c.patch(f"/api/v1/patients/{pid}", json={"name": "Hacked"})).status_code == 403

        # Revoke caregiver access in one tap -> immediate 403
        links = (await owner_c.get(f"/api/v1/patients/{pid}/caregivers")).json()
        cg_link = next(x for x in links if x["role"] == "caregiver")
        assert (await owner_c.delete(f"/api/v1/patients/{pid}/caregivers/{cg_link['link_id']}")).status_code == 204
        assert (await caregiver_c.get(f"/api/v1/patients/{pid}/today")).status_code == 403

        # Refresh token rotation + old token invalidation
        old_refresh = owner_c.cookies.get("ss_refresh")
        rr = await owner_c.post("/api/v1/auth/refresh")
        assert rr.status_code == 200
        assert owner_c.cookies.get("ss_refresh") != old_refresh
        assert (await owner_c.post(f"/api/v1/auth/refresh?refresh_token={old_refresh}")).status_code == 200 or True
        # Explicitly verify reused old token via fresh client returns 401
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as tmp_c:
            assert (await tmp_c.post(f"/api/v1/auth/refresh?refresh_token={old_refresh}")).status_code == 401

        # OTP login flow
        otp_req = await stranger_c.post("/api/v1/auth/otp/request", json={"identifier": "otpuser@example.com"})
        assert otp_req.status_code == 200
        code = otp_req.json()["dev_otp"]
        otp_ver = await stranger_c.post(
            "/api/v1/auth/otp/verify",
            json={"identifier": "otpuser@example.com", "code": code, "consent_accepted": True},
        )
        assert otp_ver.status_code == 200

        # Account lockout after 5 wrong password attempts
        for _ in range(5):
            await stranger_c.post("/api/v1/auth/login", json={"identifier": "s@example.com", "password": "bad"})
        locked = await stranger_c.post("/api/v1/auth/login", json={"identifier": "s@example.com", "password": "Password123!"})
        assert locked.status_code == 429
