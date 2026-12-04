# Privacy Policy (Plain-Language Summary — SwasthSaathi)

SwasthSaathi follows India Digital Personal Data Protection (DPDP) Act 2023 principles: **data minimisation, purpose limitation, explicit consent, and full user control.**

1. **What we store:** Your account identifier (email or phone), patient profile (name, age, timezone, meal slots), prescription records you confirm, dose logs, optional vitals, and attached documents.
2. **How prescription photos are handled:** Uploaded photos are checked for file size (≤10 MB) and MIME signature, re-encoded to strip camera EXIF/GPS metadata, and deleted immediately after you confirm your prescription unless you explicitly check *"Keep prescription photo in timeline"*.
3. **Optional AI fallback:** Off by default. Even when enabled on the server, no scan leaves Tesseract unless you explicitly tick consent for that scan.
4. **No third-party trackers:** SwasthSaathi includes zero advertising SDKs, analytics trackers, or medicine-selling integrations.
5. **No PHI in logs:** Medicine names, raw OCR text, and patient identifiers are excluded from INFO HTTP logs.
6. **Your rights:** You can hide medicine names from caregivers (sharing taken/missed counts only), revoke any caregiver in one tap, export all data (`JSON`, `CSV`, `PDF`), or permanently delete your account and every associated row and file (`DELETE /api/v1/me`).
