# Security Policy — SwasthSaathi

## Implemented Protections
- **Password hashing:** Argon2id (`argon2-cffi`).
- **Session security:** Short-lived JWT access tokens (15 min) + rotating revocable refresh tokens (30 days) stored hashed in DB and sent in `httpOnly`, `SameSite=Lax`, `Secure` (production) cookies.
- **CSRF protection:** Double-submit `ss_csrf` cookie paired with `X-CSRF-Token` header on mutating cookie-authenticated requests.
- **Role-Based Access Control:** Every patient endpoint enforces `CareLink` ownership/caregiver/viewer roles (`401`/`403` otherwise).
- **Rate limiting & lockout:** SlowAPI limits auth and scan endpoints; 5 failed logins trigger exponential account lockout.
- **Upload hardening:** Magic-byte MIME validation, 10 MB size cap, EXIF stripping via Pillow re-encode, random UUID storage outside web root.
- **Optional at-rest encryption:** Configure `FIELD_ENCRYPTION_KEY` (Fernet) in `.env` to encrypt sensitive OCR raw text and doctor names.

## Reporting a Vulnerability
Do not open a public GitHub issue with sensitive details. Email the repository maintainer privately or open a GitHub Security Advisory.
