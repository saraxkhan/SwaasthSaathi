# SwasthSaathi Architecture

## Overview

SwasthSaathi wraps a proven Python OCR, NLP, and missed-dose risk core inside a FastAPI API + SQLAlchemy database + background APScheduler worker, paired with a React + TypeScript + Vite Progressive Web App (`web/`).

```
┌──────────────────────────────────┐
│  React 18 + Vite PWA (web/)      │
│  Workbox SW + IndexedDB queue    │
│  Web Push + SpeechSynthesis      │
└────────────────┬─────────────────┘
                 │ HTTPS / JSON + httpOnly JWT Cookies + CSRF
┌────────────────▼─────────────────┐
│  FastAPI Backend (backend/)      │
│  Routers: auth, patients, scans, │
│  doses, family, push, vitals, me │
└───────┬──────────────────┬───────┘
        │                  │
┌───────▼──────────┐ ┌─────▼────────────────────┐
│  SQLAlchemy 2    │ │  Python ML / OCR Core    │
│  SQLite (dev)    │ │  extractor, line_clf,    │
│  Postgres (prod) │ │  ner_tagger, risk,       │
│  Alembic         │ │  reminders, notifier     │
└──────────────────┘ └──────────────────────────┘
```

## Key Components

- **`backend/app/core/`**: Re-exports root `extractor.py`, `line_classifier.py`, `ner_tagger.py`, `risk.py`, `reminders.py`, and `notifier.py` with zero logic duplication.
- **`backend/app/workers/scheduler.py`**: APScheduler background worker handling 0m / +15m / +60m escalation reminders, nightly missed-dose materialisation, and daily/weekly caregiver digests.
- **`web/src/sw.ts`**: Custom Workbox `injectManifest` service worker caching schedules (`StaleWhileRevalidate`), keeping auth network-only, handling push action buttons (`Taken` / `Snooze 10 min`), and triggering offline queue replay on `sync`.
- **`legacy_streamlit` (`app.py`)**: Maintained at repo root as a lightweight legacy/research console.
