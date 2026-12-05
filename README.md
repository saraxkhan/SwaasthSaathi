# SwasthSaathi

> **SwasthSaathi organises your records and reminders. It does not give medical advice. Confirm with your doctor or pharmacist.**
>
> *स्वास्थ्यसाथी आपके पर्चे और दवा याद दिलाने का समय व्यवस्थित रखता है। यह चिकित्सा सलाह नहीं देता है। कृपया अपने डॉक्टर या फार्मासिस्ट से पुष्टि करें।*

**SwasthSaathi** is a mobile-first, installable **Progressive Web App (PWA)** + **FastAPI** prescription organiser, medication reminder companion, and caregiver dashboard built on top of our original Python OCR, ML, and missed-dose risk engine.

It turns a printed prescription photo into a reviewed health record, timezone-aware daily schedule, offline-capable dose tracker, refill & follow-up alerts, vitals & document vault, and permission-scoped family view.

---

## Mobile PWA Screenshots (Playwright headless Chromium, `390x844`)

| Welcome & Demo Mode | Scan & Human Review | Today's Schedule | Health Timeline | Family & Caregivers |
| :---: | :---: | :---: | :---: | :---: |
| ![Welcome](screenshots/pwa_welcome.png) | ![Scan Review](screenshots/pwa_scan_review.png) | ![Today](screenshots/pwa_today.png) | ![Timeline](screenshots/pwa_timeline.png) | ![Family](screenshots/pwa_family.png) |

---

## Architecture

```
  React 18 + TypeScript + Tailwind PWA (web/)
  ├── Workbox SW (injectManifest, NetworkFirst clinical APIs, Web Push actions)
  ├── IndexedDB offline dose queue + TanStack Query + Zustand
  └── EN / HI UI + Elder-friendly large-target mode
          │
          │ HTTPS / Same-origin Proxy (/api/v1)
          ▼
  FastAPI API + Scheduler Worker (backend/)
  ├── Auth: Argon2id + HttpOnly JWT + CSRF double-submit + CareLink RBAC
  ├── Services: OCR (EXIF strip + MIME sniff + 432-med catalog), Schedule, Web Push
  ├── APScheduler: 0m / +15m / +60m caregiver escalation, quiet hours, nightly missed
  └── SQLite (dev) / PostgreSQL (prod) via SQLAlchemy 2 + Alembic
          │
          │ Direct import via backend/app/core/__init__.py
          ▼
  Shared Python Core (extractor.py, line_classifier.py, ner_tagger.py, risk.py, reminders.py, notifier.py, db.py)
```

For full details see [ARCHITECTURE.md](ARCHITECTURE.md), [API.md](API.md), [PRIVACY.md](PRIVACY.md), [SECURITY.md](SECURITY.md), [EVALUATION.md](EVALUATION.md), [DATA_SOURCES.md](DATA_SOURCES.md), [DECISIONS.md](DECISIONS.md), and [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Quickstart

### 1. Local Development (Python 3.11+ & Node 20+)

**Prerequisites:**
- **Tesseract OCR** installed on `PATH` (or set `TESSERACT_CMD` in `.env`). Install Hindi tessdata (`tesseract-ocr-hin`) for `eng+hin` OCR.
  - Windows: [UB Mannheim Tesseract installer](https://github.com/UB-Mannheim/tesseract/wiki)
  - Ubuntu/Debian: `sudo apt-get install tesseract-ocr tesseract-ocr-hin`
  - macOS: `brew install tesseract tesseract-lang`

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
cp .env.example .env

# Run backend API (http://127.0.0.1:8000)
uvicorn app.main:app --app-dir backend --reload --port 8000

# In another terminal, run the PWA frontend (http://127.0.0.1:5173)
cd web
npm install
npm run dev
```

On the Welcome screen you can click **"Try Demo Mode (Ramesh Kumar)"** for an isolated sandbox with seeded prescriptions and schedules.

*(Legacy Streamlit prototype remains runnable via `python seed_demo.py` + `streamlit run app.py`.)*

### 2. Docker Compose

```bash
cp .env.example .env
# Edit SECRET_KEY and optional VAPID_* keys in .env
docker compose up --build
```

Services defined in `docker-compose.yml`:
- `api`: FastAPI + Uvicorn with Tesseract (`eng` + `hin`)
- `worker`: Dedicated APScheduler reminder/digest worker (`python -m app.workers.run_worker`)
- `web`: Nginx serving `web/dist` with gzip, `sw.js` `no-cache`, immutable hashed assets, and `/api/` reverse proxy
- `postgres`: PostgreSQL 16 (production store)

*(Note: `docker compose` configuration is included and wired for Linux CI; Docker was not installed on the local Windows machine used during development.)*

---

## Environment Variables

| Variable | Default / Example | Purpose |
| :--- | :--- | :--- |
| `SS_DB` | `swasthsaathi.db` | Legacy Streamlit SQLite DB path |
| `DATABASE_URL` | `sqlite:///./swasthsaathi.db` | SQLAlchemy DB URI (SQLite dev / Postgres prod) |
| `SECRET_KEY` | *(required in prod)* | JWT signing secret |
| `FIELD_ENCRYPTION_KEY` | *(empty in dev)* | Optional Fernet key for resting PII columns |
| `ACCESS_TOKEN_MINUTES` | `15` | Access JWT lifetime |
| `REFRESH_TOKEN_DAYS` | `30` | Refresh token lifetime |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed browser origins |
| `TESSERACT_CMD` | *(empty = auto PATH)* | Explicit path to `tesseract` binary |
| `OCR_FALLBACK` | `none` | Optional `gemini` opt-in OCR fallback (requires user consent checkbox) |
| `GEMINI_API_KEY` | *(empty)* | Gemini key if `OCR_FALLBACK=gemini` is enabled |
| `UPLOAD_DIR` | `uploads` | Prescription & vault storage directory |
| `UPLOAD_RETENTION_DAYS` | `7` | Auto-cleanup retention window for transient scans |
| `SS_SMTP_HOST` / `PORT` / `USER` / `PASS` | *(empty = dry-run)* | SMTP config; writes `outbox.log` when unset |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | *(empty)* | Web Push keys for background reminders |
| `VAPID_CLAIMS_SUB` | `mailto:admin@swasthsaathi.local` | VAPID contact claim |
| `SENTRY_DSN` | *(empty)* | Optional PHI-scrubbed Sentry error reporting |
| `ENV` | `development` | `development`, `production`, `test`, or `worker` |

---

## PWA Install & Web Push Setup

### Installing on Mobile
- **Android Chrome:** Open the HTTPS URL, tap **Install app** in the in-app banner or browser menu -> *Install app*. Opens standalone with launcher icon.
- **iOS Safari:** Open the HTTPS URL -> tap **Share** -> **Add to Home Screen**. Notifications on iOS 16.4+ require installing to Home Screen first.

### Generating VAPID Keys for Web Push
```bash
python scripts/generate_vapid.py
```
Copy `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` into `.env` (or your Render/cloud secrets), set `VAPID_CLAIMS_SUB=mailto:you@example.com`, and restart the API + worker.

---

## Verification, Tests & Synthetic Benchmarks

### Automated Checks (latest run on Windows 11, Python 3.14, Node.js)
- **Core Python unit tests (`python tests.py -v`):** **36 passed** in `91.431s`
- **Backend API & services (`python -m pytest backend/tests -v --cov=...`):** **23 passed**, **80%** statement coverage (`1771` statements)
- **Frontend typecheck / i18n / unit tests:** `tsc --noEmit` (0 errors), `npm run check:i18n` (**156** EN/HI keys at 100% parity), `vitest run` (**5 passed**, 2 files), `vite build` (**31** Workbox SW entries precached)
- **Playwright headless Chromium E2E (`python web/tests/e2e/run_pwa_e2e.py`):** Passed end-to-end (`signup -> onboarding -> scan sample -> edit 850 mg -> confirm -> mark taken -> offline mark taken -> reconnect sync -> caregiver invite & accept`)
- **Lint (`ruff check`):** `backend/` and `scripts/backup_db.py` passed cleanly; `scripts/backup_db.py` verified producing gzipped SQLite snapshots.

### Extraction & Risk Evaluation (**Synthetic Data Only**)

> **Warning:** Numbers below are measured strictly on **synthetic printed English prescriptions** (`synth.py` with 7 Windows fonts: `arial`, `calibri`, `segoeui`, `times`, `georgia`, `consola`, `cour`) and **simulated patient adherence histories** (`risk.py`). They do **not** represent real-world clinical OCR accuracy on handwritten Indian prescriptions. See [EVALUATION.md](EVALUATION.md).

**Prescription extraction (`evaluate.py --synthetic 40` & `compare_models.py`, 162 ground-truth medicines):**

| Pipeline | Found | False Positives | Precision | Recall | F1 | Dose Acc | Timing Acc | Duration Acc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Rule-based (`extractor.py`) | 103 | 2 | 0.981 | 0.636 | 0.772 | 0.893 | 0.854 | 0.883 |
| Hybrid ML Line + Rules | 120 | 8 | 0.938 | 0.741 | 0.828 | 0.908 | 0.867 | 0.892 |
| NER Tagger (Independent) | 131 | 6 | 0.956 | 0.809 | 0.876 | 0.908 | 0.855 | 0.893 |
| NER Tagger (Greedy MEMM) | 138 | 7 | 0.952 | 0.852 | 0.899 | 0.862 | 0.848 | 0.899 |

**Missed-dose risk prediction (`eval_risk.py`, 400 synthetic patients / 7,980 test rows, miss rate 0.247):**

| Model / Baseline | ROC AUC | Avg Precision | Brier | Precision | Recall | Threshold |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Prevalence baseline | 0.500 | 0.245 | 0.185 | 0.000 | 0.000 | — |
| Last-dose-missed baseline | 0.581 | 0.290 | 0.193 | 0.367 | 0.368 | — |
| Logistic Regression | 0.628 | 0.342 | 0.178 | 0.300 | 0.731 | 0.2 |
| Gradient Boosting | 0.632 | 0.340 | 0.178 | 0.297 | 0.745 | 0.2 |

---

## Limitations & Roadmap

- **No medical advice or pharmacy ordering:** Record-keeping and reminders only. Every extracted medicine requires human confirmation before saving.
- **No handwriting OCR model yet:** Printed English and Devanagari Hindi (`eng+hin` where installed) are supported; cursive handwriting requires manual correction on the review screen.
- **Synthetic evaluation only:** No `real_rx/` dataset of photographed real prescriptions was evaluated here.
- **Planned future work:** Pill-box photo verification aid, GS1 DataMatrix strip scanning, voice check-ins, on-device WASM OCR (`Tesseract.js`) for zero-upload scanning, and ABDM/ABHA documentation alignment.

---

## License

Not intended for production medical use.
