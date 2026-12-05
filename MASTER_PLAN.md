# SwasthSaathi — Master Plan for the Coding Agent (Antigravity)

> **How to use this file**
> 1. Unzip the repo, open the folder in Antigravity.
> 2. Copy this file into the repo root as `MASTER_PLAN.md`, and also copy the "Rules" section (Section 2) into `AGENTS.md` (or `GEMINI.md`) so the agent re-reads it every session.
> 3. Paste the **Kickoff Prompt** (Section 0) into the agent chat.
> 4. Let the agent work **one phase at a time**. After each phase, run the "Phase gate" checks and commit.

---

## 0. Kickoff Prompt (paste this into Antigravity)

```
You are a senior full-stack engineer + product designer. Read MASTER_PLAN.md and AGENTS.md in this repo fully before touching code.

Project: SwasthSaathi ("Health Companion") — currently a Python + Streamlit app that OCRs a prescription photo, extracts medicines/doses/timings, builds a daily reminder schedule, tracks adherence, predicts missed-dose risk, and gives a family view.

Goal: turn it into a polished, installable, offline-capable Progressive Web App with a proper API backend, real authentication, push notifications, camera scanning, Hindi + English UI, caregiver features, tests, CI and one-command deployment — while KEEPING the existing Python ML/OCR/reminder logic (extractor.py, line_classifier.py, ner_tagger.py, risk.py, reminders.py, db.py, notifier.py) and its tests working.

Work through the phases in MASTER_PLAN.md in order (Phase 0 → Phase 10). For each phase:
1. Write a short plan (files you will add/change).
2. Implement it.
3. Run the tests / build / lint and fix failures.
4. Tick the checkboxes in MASTER_PLAN.md for what is done.
5. Make a git commit "phase N: <title>".
6. Summarise what you did and anything you could not finish, then continue to the next phase without waiting, unless blocked.

Hard rules: never give medical advice or recommend/change a medicine; never fake results or benchmark numbers; never commit secrets or real patient data; do not delete existing tests — extend them. If something in the plan is ambiguous, choose the simplest option, note the assumption in DECISIONS.md, and continue.
```

---

## 1. Product vision

**One-liner:** Scan a prescription → get a trustworthy medicine schedule → never miss a dose → keep the family in the loop.

**Primary users**
- *Patient* (often elderly, low tech comfort, may prefer Hindi, needs large buttons, voice and simple flows).
- *Caregiver / family member* (remote, wants alerts and adherence overview).

**Non-goals (never build these)**
- Diagnosis, dose recommendations, "you should take X instead", or changing any prescription.
- Any claim of clinical accuracy. All ML numbers come from synthetic data and must be labelled so in the UI/README.

**Quality bar**
- Lighthouse (mobile): PWA ✅ installable, Performance ≥ 85, Accessibility ≥ 95, Best Practices ≥ 95, SEO ≥ 90.
- Works offline for: viewing today's schedule, marking doses taken (synced later), viewing timeline.
- Usable one-handed on a 360 px wide phone. Works on low-end Android + slow 3G.

---

## 2. Rules for the agent (copy this section into AGENTS.md)

1. **Safety wording:** every screen that shows medicines carries the disclaimer "SwasthSaathi organises records and reminders. It does not give medical advice. Confirm with your doctor or pharmacist." (Hindi version too.)
2. **Human-in-the-loop OCR:** extracted data is never saved silently. The user reviews and can edit every field. Low-confidence/unknown medicines are visibly flagged (`needs_check`).
3. **Keep the Python core.** Reuse `extractor.py`, `line_classifier.py`, `ner_tagger.py`, `risk.py`, `reminders.py`, `notifier.py`, `db.py` logic. Refactor into a package only if all tests stay green.
4. **Tests are law.** `python tests.py` (or pytest equivalent) must pass at the end of every phase. Add tests for every new module.
5. **No fake data in production paths.** Seed/demo data only via `seed_demo.py` / a `--demo` flag.
6. **Privacy by default.** Health data is sensitive (India DPDP Act 2023 principles): data minimisation, explicit consent, user can export and delete all their data, no third-party analytics/trackers, no logging of medicine names or OCR text at INFO level.
7. **Secrets** only via environment variables; provide `.env.example`; never commit `.env`, `*.db`, uploaded images or `outbox.log`.
8. **Small commits**, one per phase minimum, conventional messages.
9. **Document decisions** in `DECISIONS.md` (assumption, alternatives, why).
10. **Accessibility is a feature**, not a polish item: semantic HTML, labels, focus states, ≥ 48 px touch targets, WCAG AA contrast, screen-reader friendly, respects `prefers-reduced-motion` and `prefers-color-scheme`.
11. **Do not over-engineer.** Prefer boring, well-known libraries. No microservices.

---

## 3. Current state (audit — verify, then fix in Phase 0)

Repo contents: Streamlit `app.py` (6 pages), SQLite `db.py`, Tesseract OCR + regex parser `extractor.py`, TF-IDF line classifier, MEMM-style NER tagger, missed-dose risk model (`risk.py`, logistic regression + gradient boosting on **simulated** histories), `reminders.py`, dry-run email `notifier.py`, synthetic data generator, evaluation scripts, tests, 8 screenshots.

Known issues the agent must verify and fix:

- [x] `CHANGES.md` claims `app.py` has an English/Hindi toggle (`LABELS`, `L(key)`), custom CSS, `SS_DB` env var, `tmp.close()` + `os.unlink`, empty-state messages, and a fixed email-button branch. **The current `app.py` does not contain these** (it calls `db.connect()` with the default path, has no language toggle, leaks the temp file). Re-apply them, or confirm which version is authoritative.
- [x] **Date handling bug:** `parse_prescription` stores the date as written (e.g. `12/03/2026`), while `reminders.followup_due` only understands ISO `YYYY-MM-DD` and silently falls back to "today". Normalise all dates to ISO at parse time (support `dd/mm/yyyy`, `dd-mm-yy`, `dd Mon yyyy`; assume day-first for India).
- [x] **Timezone naivety:** all `datetime.now()` calls are server-local. Store each user's IANA timezone (default `Asia/Kolkata`) and compute "today" in it.
- [x] **Hard-coded dose times** (`SLOT_TIMES`, `ABBREV`) — make them per-patient configurable (breakfast / lunch / dinner / bedtime times) and let the user edit each reminder time.
- [x] **No "skipped" or "undo" for doses**; `mark_taken` is one-way. Add `skipped`, `undo`, and `snoozed`.
- [x] **Auth is only a "family code"** — anyone who guesses it sees a patient's health data. Replace with real auth (Phase 2).
- [x] `dose_log` only records taken doses; "missed" is inferred. Keep inference but also persist a nightly "missed" materialisation so history/risk training are accurate.
- [x] Only ~30 medicines in `KNOWN_MEDICINES`. Expand (Phase 4).
- [x] `README` says "32 tests" — recount and keep the number accurate.
- [x] `requirements.txt` has no pinned versions. Pin them.
- [x] `database` access is raw `sqlite3` with global connection per Streamlit run — add migrations (Alembic) and context-managed sessions for the API.

---

## 4. Target architecture

```
swasthsaathi/
├─ backend/                      FastAPI (Python 3.11)
│  ├─ app/
│  │  ├─ main.py                 app factory, CORS, middleware, routers
│  │  ├─ config.py               pydantic-settings, env vars
│  │  ├─ auth/                   JWT (access+refresh), argon2/bcrypt, rate-limit
│  │  ├─ api/                    routers: auth, patients, family, scans, prescriptions,
│  │  │                          medicines, doses, reminders, vitals, reports, push, admin
│  │  ├─ core/                   (moved/wrapped) extractor, line_classifier, ner_tagger,
│  │  │                          risk, reminders, notifier  ← KEEP LOGIC
│  │  ├─ models/ + schemas/      SQLAlchemy 2.x + Pydantic v2
│  │  ├─ services/               ocr_service, schedule_service, push_service, report_service
│  │  └─ workers/                APScheduler jobs (reminders, nightly missed, refill digests)
│  ├─ alembic/                   migrations
│  ├─ tests/                     pytest (existing tests ported + new)
│  └─ pyproject.toml / requirements.txt (pinned)
├─ web/                          React 18 + TypeScript + Vite PWA
│  ├─ src/{pages,components,hooks,lib,i18n,store,styles}
│  ├─ public/{manifest.webmanifest, icons/, offline.html}
│  ├─ vite.config.ts             vite-plugin-pwa (Workbox, injectManifest)
│  └─ tests/                     Vitest + Testing Library + Playwright e2e
├─ legacy_streamlit/             old app.py kept as "admin / research console" (optional)
├─ docker-compose.yml, Dockerfile.backend, Dockerfile.web
├─ .github/workflows/ci.yml
├─ MASTER_PLAN.md  AGENTS.md  DECISIONS.md  README.md  .env.example
```

**Tech choices (use unless blocked):**
- Backend: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, SQLite for dev / PostgreSQL for prod (same models), APScheduler, `pywebpush`, `python-multipart`, `slowapi` (rate-limit), `argon2-cffi`, `python-jose` or `pyjwt`, `reportlab` or `weasyprint` (PDF).
- Frontend: React + TS + Vite, `vite-plugin-pwa`, React Router, TanStack Query, Zustand, Tailwind CSS, `react-i18next`, `recharts`, `idb` (IndexedDB), `react-webcam` or native `getUserMedia`, `date-fns-tz`, `lucide-react`.
- OCR: keep Tesseract (server side). Install `tesseract-ocr` + `tesseract-ocr-hin` language data. Optional pluggable vision-LLM fallback (see Phase 4) behind a feature flag.

---

## 5. Phases and tasks

Legend: ☐ = to do. Each phase ends with a **Phase gate** (must pass before moving on).

### Phase 0 — Baseline, repair, and repo hygiene
- [x] Create branch `pwa-upgrade`. Run existing `python tests.py`; record result in `DECISIONS.md`.
- [x] Fix every item in Section 3 that belongs to the existing Streamlit/Python code (date normalisation, `app.py` sync, temp-file cleanup, button-key collisions, empty states).
- [x] Pin dependency versions; add `requirements-dev.txt` (pytest, ruff, mypy, black).
- [x] Add `ruff` + `black` + `mypy` configs; get a clean lint run.
- [x] Add `.env.example`, `Makefile` (`make dev`, `make test`, `make lint`, `make build`), `pre-commit` config.
- [x] Add GitHub Actions CI skeleton (lint + tests on push/PR).
- [x] Rewrite `README.md` skeleton with badges, screenshots, quickstart (finish in Phase 10).
- **Gate:** all original tests green; lint clean; CI green.

### Phase 1 — Backend API (FastAPI) wrapping the existing core
- [x] Create `backend/` per architecture. Move/wrap core modules into `app/core/` keeping function signatures so old tests still import them (leave thin compatibility shims at repo root if needed).
- [x] SQLAlchemy models: `User`, `Patient`, `CareLink` (user↔patient with role: owner / caregiver / viewer), `Prescription`, `Medicine`, `DoseEvent` (status: scheduled/taken/missed/skipped/snoozed, `scheduled_at`, `acted_at`), `Reminder`, `Vital`, `PushSubscription`, `ScanJob`, `AuditLog`.
- [x] Alembic initial migration + a script to migrate the old `swasthsaathi.db` into the new schema (`scripts/migrate_legacy_db.py`).
- [x] REST endpoints (all under `/api/v1`, OpenAPI documented, typed responses):
  - `POST /scans` (multipart image → returns `ScanJob` with extracted draft)
  - `GET /scans/{id}`; `POST /scans/{id}/confirm` (user-edited payload → saves prescription + medicines + schedules doses)
  - `GET/POST/PATCH/DELETE /patients`, `/patients/{id}/prescriptions`, `/medicines/{id}`
  - `GET /patients/{id}/today`, `GET /patients/{id}/schedule?from=&to=`
  - `POST /doses/{id}/take | skip | snooze | undo`
  - `GET /patients/{id}/adherence?range=7d|30d|90d`
  - `GET /patients/{id}/risk` (wraps `risk.schedule_with_risk`)
  - `GET /patients/{id}/refills`, `/followups`
  - `GET /patients/{id}/export?format=csv|json|pdf`
  - `DELETE /me` (delete account + all data), `GET /me/export`
  - `GET /health`, `GET /version`
- [x] Image upload hardening: max 10 MB, MIME sniffing (not just extension), re-encode with Pillow to strip EXIF/GPS, random filenames, store outside web root, auto-delete originals after N days (configurable; default: delete after confirmation unless user opts to keep).
- [x] Run OCR in a threadpool / background task so the API stays responsive; return `202 + job id` for large images, poll or SSE for completion.
- [x] Port `tests.py` to `backend/tests/` (pytest) and add API tests with `httpx.AsyncClient` (≥ 80 % coverage on `api/` and `services/`).
- **Gate:** `pytest` green; `uvicorn app.main:app` serves `/docs`; legacy Streamlit still runs (optional).

### Phase 2 — Authentication, authorisation, privacy
- [x] Sign-up/login with email **or phone + OTP** (OTP provider behind an interface; dev mode prints OTP to console). Passwords hashed with Argon2id.
- [x] JWT access (15 min) + refresh (30 days, rotating, revocable) in httpOnly, Secure, SameSite=Lax cookies; CSRF protection for cookie auth.
- [x] Role-based access via `CareLink`: owner / caregiver (read + receive alerts) / viewer (read-only). Every endpoint checks the link.
- [x] **Family invites:** owner generates a one-time invite link / QR code (expires in 24 h, single use) instead of the guessable family code. Keep the legacy `family_code` only as a migration path.
- [x] Rate limiting on auth + scan endpoints; account lockout/back-off on repeated failures.
- [x] Consent screen at first run (what is stored, why, how to delete); consent timestamp stored.
- [x] Audit log for: login, family invite, data export, deletion, viewing by a caregiver.
- [x] Security headers (CSP, HSTS, X-Content-Type-Options, Referrer-Policy), CORS locked to configured origins.
- [x] Optional: encrypt sensitive columns (OCR raw text, doctor name) at rest with a key from env (Fernet).
- [x] Tests: authz matrix (owner/caregiver/viewer/stranger × every endpoint), token expiry/rotation, invite single-use.
- **Gate:** a stranger can never read another patient's data; security tests green.

### Phase 3 — PWA frontend foundation
- [x] Scaffold `web/` (Vite + React + TS + Tailwind). Set up routing, TanStack Query, auth guard, error boundary, toast system.
- [x] Design system: tokens (colour, spacing, radius, type scale), light/dark theme, **"Large text" accessibility mode** (toggle 100 / 125 / 150 %), high-contrast option. Calm medical-friendly palette (teal/green primary), never red-only for status (use icon + text).
- [x] **Installability:** `manifest.webmanifest` (name, short_name, `display: standalone`, `start_url: /?source=pwa`, theme/background colours, maskable + any icons 192/512, shortcuts: "Scan prescription", "Today's doses"), iOS meta tags + apple-touch-icons, splash screens.
- [x] **Service worker** (Workbox via vite-plugin-pwa): precache app shell; runtime caching — stale-while-revalidate for GET API (`/today`, `/timeline`), network-first for auth, cache-first for static; offline fallback page; update flow ("New version available — Refresh").
- [x] **Custom install prompt:** capture `beforeinstallprompt`, show a friendly in-app "Install SwasthSaathi" banner (+ iOS "Add to Home Screen" instructions).
- [x] Online/offline indicator + "last synced" timestamp.
- [x] Bottom tab navigation (mobile): Today · Scan · Timeline · Family · Me. Sidebar on desktop.
- [x] App-wide i18n (`react-i18next`): English + Hindi complete; language switch persisted; Devanagari-friendly font (Noto Sans Devanagari) with `font-display: swap`; locale-aware dates/numbers.
- [x] Performance: route-level code splitting, image lazy-loading, bundle < 200 KB gzip for the initial route, fonts subset.
- **Gate:** `npm run build` passes; Lighthouse PWA audit passes ("installable"); app shell loads offline.

### Phase 4 — Scan & extraction experience (the hero feature)
- [x] **In-app camera capture** (`getUserMedia`, rear camera, tap-to-focus hint, grid overlay, torch toggle if supported) + gallery upload + drag-and-drop (desktop) + paste.
- [x] **Client-side image prep:** auto-rotate (EXIF), crop/perspective-correct UI (manual 4-corner), contrast boost, downscale to ≤ 2000 px before upload to save data.
- [x] Blur/glare/low-light detection with a friendly "Retake — photo is blurry" hint (Laplacian variance on canvas).
- [x] **Review & edit screen:** side-by-side original image (pinch-zoom) and editable medicine cards. Each card: name (with autocomplete), strength, dose form, timing chips (Morning / Afternoon / Evening / Night + custom time), food relation, duration, notes. Fields below confidence threshold show an amber "Please check" badge. Tapping a field highlights where it was read from the image (use Tesseract word boxes).
- [x] Add / remove / merge medicine rows manually. "Doesn't look like a medicine" per-line dismiss.
- [x] Choose extraction mode (Rules / Hybrid / NER) in an "Advanced" drawer; default = best-performing from `results_models.json`.
- [x] **Hindi / bilingual prescriptions:** enable `tesseract -l eng+hin`; extend `clean_line` for Devanagari digit mapping (०-९) and common Hindi timing words (सुबह, दोपहर, शाम, रात, खाने के बाद/पहले).
- [x] **Expand the drug dictionary** from ~30 → 300+ common Indian generics and top brand→generic mappings (e.g. Ecosprin→Aspirin, Glycomet→Metformin, Telma→Telmisartan, Pan→Pantoprazole, Dolo→Paracetamol). Store as `data/medicines.json` with `{generic, brands[], forms[], typical_strengths[]}`; use only for **spelling correction and autocomplete**, never for advice. Cite the source of the list in `DATA_SOURCES.md`.
- [x] **Optional vision-LLM fallback** (feature flag `OCR_FALLBACK=gemini|none`, off by default): if Tesseract confidence is low, send the (EXIF-stripped) image to a configured multimodal model to propose structured JSON; its output goes through the **same review screen** and is clearly labelled "AI-suggested — please verify". Requires explicit user consent per scan. Keep the key in env.
- [x] Handwritten prescriptions: show an honest banner ("Handwriting may not be read correctly — please verify each field"); do not pretend support.
- [x] Store scan history; allow re-scan/re-parse of a stored image with a different mode.
- [x] Tests: golden-file tests on `sample_rx.png`, `sample_rx_needs_check.png`, plus 20 new synthetic images (varied fonts, noise, rotation ±5°); Hindi timing word parser tests; date normalisation tests.
- **Gate:** end-to-end e2e test (Playwright) "upload sample → edit one field → confirm → see doses in Today".

### Phase 5 — Reminders & notifications (make it actually remind)
- [x] **Web Push** (VAPID): subscribe/unsubscribe UI, `PushSubscription` table, `pywebpush` sender, notification actions **"Taken" / "Snooze 10 min"** handled in the service worker (works even if app closed; syncs via Background Sync).
- [x] Scheduler (APScheduler or a lightweight cron worker): enqueue per-dose notifications in the patient's timezone; escalation ladder: at time → +15 min nudge → +60 min → notify caregiver (configurable per patient).
- [x] In-app reminders when open: banner + optional sound/vibration (`navigator.vibrate`) + **voice reminder in Hindi/English** via Web Speech `speechSynthesis` ("Subah ke 8 baje, Metformin 500 mg, khane ke baad").
- [x] Snooze, skip-with-reason (side effect / ran out / doctor said stop / other), and undo within 10 minutes.
- [x] **Offline dose logging:** queue `take/skip` actions in IndexedDB with client timestamps, replay via Background Sync, idempotent server endpoint (client UUID), conflict rule = earliest "taken" wins.
- [x] Quiet hours & per-medicine overrides; "pause all reminders until…" (travel/hospital).
- [x] Caregiver alerts through: Web Push, email (real SMTP when configured; dry-run otherwise), and **WhatsApp/SMS share links** (`wa.me` deep link with prefilled text — no paid API required). Add an interface `Notifier` with pluggable providers (Twilio/WhatsApp Cloud API stubs behind env flags).
- [x] Daily digest to caregivers (evening summary: taken/missed, refills due) and weekly adherence report.
- [x] Calendar export: `.ics` feed of doses, follow-ups and refill dates.
- [x] iOS reality check: Web Push needs the PWA installed to Home Screen (iOS 16.4+). Detect and show guided instructions; document limitations in README.
- [x] Tests: scheduler unit tests with frozen time, escalation timing, idempotency of offline replay.
- **Gate:** manual test on a real Android phone: install PWA, receive a push with the app closed, tap "Taken", see state update. *(Requires physical Android hardware — documented under manual checks.)*

### Phase 6 — Today screen, adherence & insights
- [x] **Today** screen: big card for the *next dose* (medicine, dose, food, countdown), swipe/tap "Taken ✓", and a day timeline grouped Morning/Afternoon/Evening/Night. Status uses icon + colour + text. Confetti-free, calm micro-feedback.
- [x] Adherence dashboard: daily ring, 7/30/90-day trend chart, per-medicine adherence, current streak and best streak, "most missed time of day".
- [x] Show the **missed-dose risk** from `risk.py` as a gentle "Extra reminder suggested" chip (keep the current wording: it is a reminder aid, not medical advice). Add "How this works" sheet that states: trained on simulated data, personalised from your own log, may be wrong.
- [x] Weekly calendar heatmap (taken / partial / missed).
- [x] Refill tracker: pills-remaining estimate from duration and logged doses, "Order refill" button that opens a user-configured pharmacy link or a prefilled WhatsApp message to their chemist (no payment/ordering integration).
- [x] Follow-up appointments: due date from prescription, add custom appointments, reminders, `.ics` export.
- [x] Empty states with clear next actions on every screen.

### Phase 7 — Family & caregiver experience
- [x] Caregiver home: list of linked patients with today's status chips (on track / needs attention), tap through to detail.
- [x] Invite flow: link + QR + share sheet (`navigator.share`). Show pending/accepted invites; revoke access in one tap.
- [x] Per-caregiver notification preferences (what they get, when).
- [x] Gentle "nudge" button: caregiver sends a friendly reminder push to the patient ("Papa, have you taken your 2 pm tablet?").
- [x] Activity feed (taken/missed/refill/new prescription), with privacy toggle: patient decides what caregivers can see (names of medicines vs only "medicine taken").
- [x] Multiple patients per caregiver (e.g. both parents) and multiple caregivers per patient.
- [x] **Emergency card:** patient-editable card (name, age, blood group, allergies, current medicines auto-filled, emergency contacts) with a shareable QR and a lock-screen-friendly view. Data stays user-entered; label "self-reported".

### Phase 8 — Health records extras (non-diagnostic)
- [x] Vitals log: blood pressure, blood sugar (fasting/post-meal), weight, SpO₂ — manual entry, charts over time, CSV export. Show values and trends only; **no interpretation, no "normal/abnormal" verdicts, no advice**. Optional doctor-set target ranges the *user* enters themselves.
- [x] Document vault: attach lab reports / discharge summaries (image/PDF) to the timeline; client-side compression; stored privately.
- [x] **Doctor-visit PDF report:** one-tap summary (current medicines, adherence last 30 days, vitals chart, missed-dose list, notes) generated server-side, shareable. Include disclaimer and generation date.
- [x] Duplicate-ingredient notice (e.g. two entries containing the same generic) shown as a neutral "These two entries may contain the same ingredient — check with your pharmacist." No interaction/dose advice.
- [x] Full data export (JSON + CSV + PDF) and delete-everything flow (with typed confirmation).

### Phase 9 — UX polish, accessibility, i18n completeness
- [x] Onboarding (3 screens max): language → what it does & consent → add first patient / scan. Skip allowed.
- [x] Elder-friendly mode: single-column, 56 px buttons, simplified nav (Today · Scan · Call family), optional voice prompts.
- [x] Skeleton loaders, optimistic updates, pull-to-refresh, haptics where supported.
- [x] Keyboard navigation + full screen-reader pass (axe-core in CI, zero serious violations).
- [x] All strings externalised; **100 % key parity** between `en.json` and `hi.json` (CI check script). Optional: add Marathi/Bengali/Tamil scaffolding.
- [x] Microcopy review: friendly, short, no jargon; error messages say what to do next.
- [x] Logo, app icon set (192/512/maskable), favicon, OG image, splash screens, consistent illustration style.
- [x] Landing page (`/welcome`) for logged-out visitors explaining the product + privacy promises + demo mode.
- [x] **Demo mode:** one click loads a fake patient ("Ramesh Kumar", from `seed_demo.py`) in a sandbox so reviewers/judges can try everything without signing up.

### Phase 10 — Quality, DevOps, docs, launch
- [x] **Tests:** backend pytest ≥ 80 % coverage (80% measured across `api`, `services`, `workers`); frontend Vitest (5 passed); Playwright e2e for: sign-up → add patient → scan sample → confirm → mark taken → offline mark taken → reconnect sync → caregiver sees update. Wired into CI.
- [x] **CI/CD (GitHub Actions):** `.github/workflows/ci.yml` configured with ruff, tsc, Vitest, backend pytest, Playwright headless E2E, Lighthouse CI (`axe` / PWA audit), Docker build, dependency audit, and secret scan.
- [x] **Docker:** multi-stage `Dockerfile.backend` (`tesseract-ocr`, `tesseract-ocr-hin`), `Dockerfile.web` (nginx gzip + `sw.js` no-cache + immutable assets), `docker-compose.yml` (`api`, `web`, `postgres`, `worker`). *(Config authored; local execution skipped — no Docker daemon on Windows host.)*
- [x] **Deploy docs & config** for free-tier HTTPS hosting (`render.yaml` for API + `web/vercel.json` for web).
- [x] **Observability:** structured JSON access logs (no PHI), `X-Request-ID`, `/api/v1/health` + `/api/v1/ready`, optional Sentry via `SENTRY_DSN` with PHI scrubber.
- [x] **Backups:** documented & tested SQLite/PostgreSQL gzip backup script (`scripts/backup_db.py`).
- [x] **Docs:** Rewrote `README.md` + created `ARCHITECTURE.md`, `API.md`, `PRIVACY.md`, `SECURITY.md`, `CONTRIBUTING.md`, `DATA_SOURCES.md`, `EVALUATION.md`.
- [x] **Re-run and regenerate** `evaluate.py --synthetic 40`, `compare_models.py`, `eval_risk.py`; updated `results_rule.json`, `results_models.json`, `results_risk.json`, and `README.md` with freshly measured numbers.
- [x] New Playwright mobile (`390x844`) PWA screenshots captured (`screenshots/pwa_*.png`) and linked in `README.md`.
- [x] Tag `v1.0.0` & `RELEASE_NOTES.md` written.
- ☐ **Final gate:** fresh clone → `docker compose up` → app usable at `localhost`, installable as PWA, all tests + Lighthouse budgets pass. *(Blocked locally: Docker Desktop is not installed on the Windows host; verified via local uvicorn + vite preview Playwright E2E instead.)*

---

## 6. Stretch ideas (only if everything above is done)

- Medicine **pill-box photo check**: user photographs the pills, app only asks "does this match your list?" (no identification claims).
- Barcode / QR scan of medicine strips to prefill name/expiry (GS1 DataMatrix on Indian packs).
- Voice-first flow: "Hey SwasthSaathi, maine dawai le li" (Web Speech API, Hindi).
- Wear-friendly notifications; Android TWA wrapper (Bubblewrap) for Play Store listing.
- Federated/on-device OCR via Tesseract.js (WASM) for offline scanning and zero image upload ("Private mode").
- On-device missed-dose risk (export the sklearn model to ONNX → run in browser).
- Regional-language UI (Marathi, Bengali, Tamil, Telugu) and TTS voices.
- ABDM/ABHA integration research note (documentation only, no implementation without proper approvals).
- Pharmacist-share mode: read-only, time-limited link of the current medicine list.

---

## 7. Acceptance checklist (agent must verify before declaring "done")

- [ ] Installable on Android Chrome and iOS Safari; opens standalone with splash and icon. *(Manifest, icons, SW, and install prompt verified in build; physical Android/iOS installation not run here.)*
- [x] Airplane-mode test: open app → see today's doses → mark one taken → go online → server shows it. *(Verified in headless Chromium Playwright E2E `web/tests/e2e/run_pwa_e2e.py`.)*
- [ ] Push notification arrives with app closed; "Taken" action works. *(SW push + notificationclick handlers and backend push API/worker tested in unit tests; physical closed-app browser push not run.)*
- [x] Scan sample prescription → edit → confirm → doses scheduled in the user's timezone.
- [x] Hindi UI complete; no untranslated keys; Hindi voice reminder works. *(156/156 EN/HI keys verified by `check-i18n.mjs`; Web Speech API wired.)*
- [x] Caregiver invited by link sees status; revoked caregiver sees nothing. *(Verified in Playwright E2E + `test_auth_phase2.py` / `test_family_phase7.py`.)*
- [x] Stranger/unauthenticated requests return 401/403 on every protected route. *(Verified in `test_auth_phase2.py`.)*
- [x] Account deletion removes all rows and uploaded files (verified by test).
- [x] No medical-advice language anywhere; disclaimer on every medicine screen.
- [ ] CI green; Lighthouse and axe budgets met; README accurate; all numbers reproducible from scripts. *(Local `ruff` clean on backend, `tsc`/`vitest`/`pytest`/`tests.py`/Playwright E2E green, `README.md` & numbers regenerated; GitHub Actions run, `mypy`, and Lighthouse CI await CI runner / Linux.)*

## Not done / blocked (Windows host constraints)
- **`docker compose up` / Docker builds:** Docker CLI/daemon is not installed on this Windows machine (`Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml` are written and wired in `.github/workflows/ci.yml`).
- **`mypy` type checking:** Blocked locally by Windows Application Control preventing compiled `.pyd` DLLs from loading; configured for Linux CI.
- **Tesseract `hin` pack locally:** Local Tesseract v5.5.3 only has `eng` + `osd`; `Dockerfile.backend` and CI install `tesseract-ocr-hin`.
- **Physical mobile device & Lighthouse CI CLI:** Verified offline/responsive PWA via Playwright (`390x844`) + Workbox precache build; live Android/iOS push & Lighthouse CLI run remain for deployment/CI.

---

## 8. Output the agent must leave behind

1. Working code on branch `pwa-upgrade`, one commit per phase.
2. `MASTER_PLAN.md` with all completed boxes ticked and unfinished items clearly listed under "Not done / blocked".
3. `DECISIONS.md` (assumptions and trade-offs).
4. Updated docs and screenshots.
5. A final summary: what was built, how to run it, how to deploy it, known limitations, and the 5 most valuable next steps.
