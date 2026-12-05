# SwasthSaathi REST API (`/api/v1`)

Interactive OpenAPI / Swagger UI is served automatically by FastAPI at `/docs` and ReDoc at `/redoc`.

## Endpoint Summary

| Group | Endpoints | Notes |
|---|---|---|
| **Health** | `GET /health`, `GET /ready`, `GET /version` | Public health check + disclaimer |
| **Auth** | `POST /auth/signup`, `/login`, `/otp/request`, `/otp/verify`, `/refresh`, `/logout`, `/demo`, `GET/PATCH /auth/me` | Argon2id, httpOnly JWT + rotating refresh cookie, CSRF header `X-CSRF-Token` |
| **Patients** | `GET/POST /patients`, `GET/PATCH/DELETE /patients/{id}`, `PATCH/DELETE /medicines/{id}` | Role-enforced via `CareLink` |
| **Scans** | `POST /scans`, `GET /scans/{id}`, `GET /scans/{id}/image`, `POST /scans/{id}/reparse`, `POST /scans/{id}/confirm`, `GET /medicines/catalog` | Image stripped of EXIF; human review mandatory before confirm |
| **Schedules & Doses** | `GET /patients/{id}/today`, `/schedule`, `/adherence`, `/risk`, `/refills`, `GET/POST /patients/{id}/followups`, `POST /doses/{id}/{take,skip,snooze,undo}` | Offline-safe idempotent `client_event_id`, earliest `taken` wins |
| **Family** | `POST/GET/DELETE /patients/{id}/invites`, `POST /invites/{token}/accept`, `GET/PATCH/DELETE /patients/{id}/caregivers`, `GET /caregiver/patients`, `GET/PUT /patients/{id}/emergency-card`, `GET /patients/{id}/activity` | Single-use 24h invites, privacy name hiding toggle |
| **Push & Calendar** | `GET /push/vapid-public-key`, `POST /push/subscribe`, `DELETE /push/unsubscribe`, `POST /patients/{id}/nudge`, `GET /patients/{id}/whatsapp-summary`, `GET /patients/{id}/calendar.ics` | VAPID Web Push, RFC 5545 calendar feed |
| **Vitals & Vault** | `GET/POST /patients/{id}/vitals`, `DELETE /vitals/{id}`, `GET /patients/{id}/vitals/export.csv`, `GET/POST /patients/{id}/documents`, `GET/DELETE /documents/{id}`, `GET /patients/{id}/duplicates`, `GET /patients/{id}/export?format=csv|json|pdf` | Non-diagnostic records only |
| **Privacy Rights** | `GET /me/export`, `DELETE /me` | Full DPDP data portability & permanent erasure |
