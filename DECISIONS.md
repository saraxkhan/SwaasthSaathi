# DECISIONS.md — Architecture & Engineering Decisions Log

## Phase 0 — Baseline, Repair & Repo Hygiene

### 1. Baseline Verification
- **Observation:** Ran `python tests.py` on branch `pwa-upgrade` before Phase 0 edits.
- **Result:** `Ran 32 tests in 14.150s — OK` (all 29 original tests + 3 `ExportDoseLogTests` passed).

### 2. Backward-Compatible Core & Compatibility Shims
- **Decision:** Keep `extractor.py`, `line_classifier.py`, `ner_tagger.py`, `risk.py`, `reminders.py`, `notifier.py`, `db.py` directly functional at repo root during Phase 0, and wrap/import them cleanly from `backend/app/core/` in Phase 1.
- **Alternatives:** Immediate full file move breaking existing scripts (`evaluate.py`, `compare_models.py`, `tests.py`, `seed_demo.py`).
- **Why:** Zero regression risk to synthetic benchmarks and all 32 existing tests stay green at every step.

### 3. Indian Day-First Date Normalisation (`normalize_date`)
- **Decision:** Normalise `dd/mm/yyyy`, `dd-mm-yy`, `dd Mon yyyy`, and ISO `YYYY-MM-DD` to ISO `YYYY-MM-DD` at parse time in `extractor.py`, and use the same normaliser inside `reminders.followup_due()`.
- **Assumption:** Unambiguous and ambiguous slash dates (`12/03/2026`) follow Indian day-first convention (`DD/MM/YYYY`), not US `MM/DD/YYYY`.

### 4. Timezone-Aware Scheduling & Configurable Dose Slots
- **Decision:** Store `timezone` (default `Asia/Kolkata`) and `slot_times_json` on `patients` via additive SQLite migrations, using Python standard-library `zoneinfo` + `tzdata` so "today" is computed in the patient's timezone.
- **Why:** Avoids heavy external timezone libraries while fixing server-local `datetime.now()` bugs.

### 5. Non-Destructive Dose States & Nightly Missed Materialisation
- **Decision:** Extend `dose_log` with `status`, `skip_reason`, `snoozed_until`, and expose `mark_skipped`, `mark_snoozed`, `undo_dose`, and `materialize_missed` while keeping `taken=1/0` and `taken_set()`/`taken_all()` unchanged for `risk.py` compatibility.

### 6. Linting & Typechecking on Windows
- **Observation:** `ruff` and `black` run cleanly via `python -m ruff` / `python -m black`. `mypy`'s compiled `mypyc` DLL extension (`librt` / `mypy.internal`) is blocked locally by Windows Application Control policy.
- **Decision:** Keep `mypy` configured in `pyproject.toml` and enabled in `.github/workflows/ci.yml` (Ubuntu Linux runner) while verifying `ruff` and `black` locally on every phase.

### 7. Preserving `KNOWN_MEDICINES` Benchmark Split Alongside Expanded 300+ Catalog
- **Observation:** `synth.py` explicitly splits `TEST_MEDS` so the first 5 drugs are in `extractor.KNOWN_MEDICINES` and the last 5 (`Nebivolol`, `Dapagliflozin`, `Teneligliptin`, `Febuxostat`, `Rabeprazole`) are out-of-dictionary to test `needs_check` flagging and OCR generalization.
- **Decision:** Keep `extractor.KNOWN_MEDICINES` unchanged for benchmark integrity, and load the expanded 300+ `data/medicines.json` catalog inside `backend/app/services/medicine_catalog.py` for UI autocomplete, brand-to-generic tagging, and duplicate-ingredient notices.
