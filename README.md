# SwasthSaathi 🩺

[![CI](https://github.com/saraxkhan/SwaasthSaathi/actions/workflows/ci.yml/badge.svg)](https://github.com/saraxkhan/SwaasthSaathi/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**SwasthSaathi** (स्वास्थ साथी — "Health Companion") turns a photo of a medical prescription into a structured health record, a daily medicine schedule, refill/follow-up alerts, and a family caregiver view.

> **Important:** SwasthSaathi organises your records and reminders. It does **not** give medical advice. Confirm with your doctor or pharmacist.

---

## Features

- **Prescription OCR** — Upload a prescription photo; Tesseract OCR + rule-based parsing extracts medicine names, doses, timings, food instructions, and duration.
- **Fuzzy name correction** — Misspelt drug names are matched against a built-in dictionary.
- **ML line classifier (hybrid mode)** — Optional TF-IDF + logistic regression classifier to separate medicine lines from non-medicine lines.
- **Confidence flags** — Low-confidence or unknown names are flagged with `needs_check` for manual review before saving.
- **Health timeline** — All past prescriptions are stored and browsable.
- **Daily reminders** — Today's schedule with taken / due now / upcoming / missed status and adherence percentage.
- **Refill & follow-up alerts** — Warnings when medicines are about to run out or a doctor follow-up is due.
- **Family view** — Relatives can view the patient's schedule and adherence using a family code.
- **Family email (dry-run)** — Missed-dose and refill updates can be emailed to family members (dry-run by default, writes to `outbox.log`).
- **English / Hindi toggle** — UI labels and reminder text in English or Hindi.

---

## Install

### Prerequisites

- **Python 3.10+**
- **Tesseract OCR** (the binary, not just the Python wrapper)

### Tesseract installation

| OS | Command |
|---|---|
| **Windows** | Download and install the [UB Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki). The installer adds Tesseract to PATH. If not, set `TESSERACT_CMD` env variable. |
| **Ubuntu/Debian** | `sudo apt install tesseract-ocr` |
| **macOS** | `brew install tesseract` |

### Python dependencies

```bash
pip install -r requirements.txt
```

### Verify installation

```bash
tesseract --version
python -c "import pytesseract; print(pytesseract.get_tesseract_version())"
```

---

## Run the app

```bash
streamlit run app.py
```

The app uses `swasthsaathi.db` by default. Set the `SS_DB` environment variable to use a different database file:

```bash
# Windows
set SS_DB=demo.db
streamlit run app.py

# Linux/macOS
SS_DB=demo.db streamlit run app.py
```

---

## Demo data

Seed a demo database with a sample patient, family members, and a parsed prescription:

```bash
python seed_demo.py
set SS_DB=demo.db
streamlit run app.py
```

---

## Tests

```bash
python tests.py
```

All tests should pass. The test suite covers:
- Prescription text parsing (medicines, doses, timings, durations, follow-up)
- OCR noise repair (`clean_line`)
- Fuzzy name correction
- End-to-end OCR on a synthetic image
- Database operations (patient, family, prescription, dose logging)
- Reminder schedule and adherence calculation
- Refill alerts and follow-up detection
- Email notifier (dry-run)
- ML line classifier
- OCR unit repair rules (ma→mg, 8D→BD, etc.)
- Seed demo idempotency
- i18n label coverage
- Dose log CSV export (`export_dose_log_csv`) for risk model training
- Named Entity Recognition (NER) token tagger (independent & MEMM greedy L-to-R decoder)
- Missed-dose risk model (feature pipeline, heuristic baseline, Logistic Regression, and Gradient Boosting)
- Phase 0 repairs: Indian day-first ISO date normalisation, patient timezone (`Asia/Kolkata`), custom slot times, skip/snooze/undo & missed materialisation

All 36 tests pass.

---

## Evaluation

### Synthetic prescriptions & model comparison

```bash
python evaluate.py --synthetic 40
python compare_models.py
python eval_risk.py
```

Results are written to `results_models.json` and `results_risk.json`. These numbers come from **synthetic printed English prescriptions** and simulated adherence logs, and should **not** be presented as real-world clinical accuracy.

### Optional transformer fine-tuning

```bash
pip install torch transformers accelerate
python train_transformer.py
```

### Real prescriptions

If a folder `real_rx/` exists with images and a `truth.json`:

```bash
python evaluate.py --dir real_rx --truth real_rx/truth.json
```

---

## Architecture

```
┌─────────────┐   ┌────────────┐   ┌──────────┐
│  app.py     │──▶│ extractor  │──▶│ Tesseract │
│ (Streamlit) │   │  .py       │   │  OCR      │
└─────┬───────┘   └─────┬──────┘   └──────────┘
      │                 │
      │           ┌─────▼──────┐
      │           │ line_      │  (optional ML)
      │           │ classifier │
      │           └────────────┘
      │
  ┌───▼───┐   ┌───────────┐   ┌───────────┐
  │ db.py │◀──│ reminders │   │ notifier  │
  │SQLite │   │   .py     │   │   .py     │
  └───────┘   └───────────┘   └───────────┘
```

- **extractor.py** — Image preprocessing, Tesseract OCR, rule-based parser, fuzzy name correction, OCR noise repair, per-line confidence scoring.
- **line_classifier.py** — TF-IDF char n-gram + logistic regression; decides whether an OCR line is a medicine line.
- **db.py** — SQLite schema and helpers for patients, family members, prescriptions, medicines, and dose logging.
- **reminders.py** — Today's schedule, adherence %, refill alerts, follow-up due dates.
- **notifier.py** — Family email updates (dry-run by default).
- **app.py** — Streamlit UI with 6 pages, i18n (English/Hindi), and a disclaimer footer.
- **synth.py** — Synthetic prescription generator for evaluation.
- **evaluate.py** — Accuracy evaluation against ground truth.
- **compare_models.py** — Compares rule-based, ML, and hybrid approaches.

---

## Limitations

1. **Synthetic evaluation only** — All accuracy numbers come from computer-generated printed English prescriptions. Real-world accuracy on handwritten or low-quality scans will be significantly lower.
2. **No handwriting support** — Tesseract OCR is designed for printed text. Handwritten prescriptions will produce poor results.
3. **English-only OCR** — The parser expects English medicine names, dose abbreviations (BD, OD, TDS, 1-0-1), and English text. Non-English prescriptions are not supported.
4. **Dry-run email by default** — Email notifications are written to `outbox.log` and not actually sent. To send real emails, configure `SS_SMTP_HOST`, `SS_SMTP_PORT`, `SS_SMTP_USER`, and `SS_SMTP_PASS` environment variables.
5. **Limited drug dictionary** — Only ~30 common Indian medicines are in the known-medicine list. Unknown names are still extracted but flagged with `needs_check`.
6. **No real chemist ordering, payments, or appointment booking** — These are listed as Future Work.
7. **No medical advice** — The app explicitly does not diagnose, recommend, or change any medicine.

---

## Future Work

- Real-time SMS/WhatsApp reminders
- Handwriting recognition (using a CNN/transformer model)
- Multi-language prescription OCR (Hindi, regional languages)
- Integration with pharmacy APIs for auto-refill
- Doctor appointment booking
- Mobile app (React Native / Flutter)

---

## License

This is a college mini-project (B.Tech CSE-AIML). Not intended for production medical use.

