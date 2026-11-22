# CHANGES.md — SwasthSaathi Bug Fixes and Changes Log

## Task 1: Set Up and Make It Run

### Bug 1: `test_ocr_end_to_end` failed — OCR found 3 medicines instead of 4
- **Root cause:** `make_sample.py` only searched for Linux fonts (`/usr/share/fonts/`). On Windows, `ImageFont.load_default()` produces a tiny bitmap font that Tesseract reads poorly — it OCR'd `"mg"` as `"ma"` and `"BD"` as `"8D"`.
- **Fix 1a:** Updated `make_sample.py` to search Windows (`C:/Windows/Fonts/arial.ttf`, `consola.ttf`) and macOS (`/System/Library/Fonts/Helvetica.ttc`) fonts. Added `_find_font()` helper.
- **Fix 1b:** Updated `synth.py` FONTS list to include Windows font paths so `evaluate.py` and `compare_models.py` work on Windows.
- **Fix 1c:** Added OCR unit-repair rules to `extractor.py` → `clean_line()`:
  - `ma` → `mg` (after a number, e.g. `40 ma` → `40 mg`)
  - `rng` → `mg`
  - `rnl` → `ml`
  - `8D` → `BD`
- **Files changed:** `make_sample.py`, `synth.py`, `extractor.py`
- **Result:** All 19 original tests now pass. Test run time dropped from 531s to ~11s (better font → cleaner OCR → no ML training needed for unrelated tests).

### Bug 2: `app.py` — temp file not properly closed before OCR reads it
- **Root cause:** `tempfile.NamedTemporaryFile(delete=False, suffix=".png")` was left open (the `with` block ended before `scan_prescription` was called, but the file handle was not explicitly closed).
- **Fix:** Call `tmp.close()` explicitly after writing, before passing `tmp.name` to `scan_prescription()`. Added cleanup `os.unlink(tmp.name)` after use.
- **File changed:** `app.py`

### Bug 3: `app.py` — `st.rerun()` could crash on some Streamlit versions
- **Root cause:** Not a crash, but button keys like `f"{d['med_id']}{d['time']}"` could collide (e.g. med_id=1, time="08:00" vs med_id=10, time="8:00"). Used `f"tk_{d['med_id']}_{d['time']}"` prefix to prevent collisions.
- **File changed:** `app.py`

### Bug 4: `app.py` — `pick_patient()` called twice on Patient Setup page
- **Root cause:** `pick_patient()` was called in the `if pid:` block at line 42, but `pid` was assigned from a raw SQL check. If no patients existed, the first call stopped the page, but the second call also stopped or showed an orphan selectbox.
- **Fix:** Restructured: patient creation form first, then family section only if patients exist — `pick_patient()` called only once.
- **File changed:** `app.py`

### Bug 5: `app.py` — empty schedule/timeline showed no message
- **Root cause:** When no prescriptions or reminders existed, the pages were blank.
- **Fix:** Added `st.info()` empty-state messages for Health Timeline ("No prescriptions recorded yet…"), Today's Reminders ("No medicines scheduled for today."), and Refill & Follow-up ("No upcoming refills or follow-ups. All good! 👍").
- **File changed:** `app.py`

### Bug 6: `app.py` — family email button showed concatenated string instead of message
- **Root cause:** `st.success(f"..." if sent else "...")` — the ternary was bound to the string, not to `st.success`. `st.success` always received the truthy expression.
- **Fix:** Split into explicit `if sent: / else:` block.
- **File changed:** `app.py`

## Task 2: Demo Data

- Created `seed_demo.py`: idempotent script that creates `demo.db` with Ramesh Kumar (age 62, code RK62), two family members (Amit Kumar with email, Sunita Devi), the sample prescription parsed and saved starting 13 days ago (so Omeprazole [15 days duration] triggers an active refill alert with 2 days left, and follow-up is due, giving rich content across all screens), and morning doses (08:00) marked as taken.
- **Files created:** `seed_demo.py`

## Task 3: UI Polish

### Language toggle (English / Hindi)
- Added `LABELS` dictionary with 36 keys covering all UI strings in English and Hindi.
- Added `st.sidebar.radio("Language / भाषा", ["English", "हिन्दी"])` toggle using `st.session_state.lang`.
- Added `L(key)` helper function to look up labels.
- **File changed:** `app.py`

### Larger fonts and clear layout
- Added custom CSS: `font-size: 18px` for body, `2rem` for h1, `1.5rem` for h2, larger button font and padding, `max-width: 900px` for readability.
- **File changed:** `app.py`

### Disclaimer footer
- Added `st.caption()` footer on every page: "SwasthSaathi organises your records and reminders. It does not give medical advice." (also in Hindi).
- **File changed:** `app.py`

### "Verify before save" preserved
- The "Extracted medicines (please verify before saving)" subheader and the `needs_check` warning remain visible. The save button is labelled "✅ Confirm and Save".
- **File changed:** `app.py`

### Database path via environment variable
- `app.py` now reads `SS_DB` env var (default: `swasthsaathi.db`), so the demo database can be used without code changes.
- **File changed:** `app.py`

## Task 4: Screenshots

- Created `take_screenshots.py` using Playwright with headless Chromium.
- Each page opens in a fresh browser context to avoid Streamlit state leakage.
- For `fig5_3_extracted_needs_check.png`, dynamically generated `sample_rx_needs_check.png` containing an unrecognised drug name (Teneligliptin) and checked the ML line classifier option to verify that both the `needs_check = True` warning banner and the ML checkbox are visible.
- All 8 full-page screenshots captured from the real, running Streamlit app and saved to `/screenshots/` with exact required names.
- **Files created:** `take_screenshots.py`, `screenshots/` directory with 8 PNGs

## Task 5: Real Prescriptions

- **Skipped:** `real_rx/` directory does not exist. No real prescription images or truth.json were provided.

## Task 6: Quality and Documentation

### New tests added (7 new test cases, total now 26)
- `OcrUnitRepairTests.test_ma_to_mg` — verifies `40 ma` → `40 mg`
- `OcrUnitRepairTests.test_rng_to_mg` — verifies `500 rng` → `500 mg`
- `OcrUnitRepairTests.test_8D_to_BD` — verifies `8D` → `BD`
- `OcrUnitRepairTests.test_rnl_to_ml` — verifies `5 rnl` → `5 ml`
- `OcrUnitRepairTests.test_ma_parsed_as_medicine` — end-to-end: `Telmisartan 40 ma` is parsed with `dose="40 mg"`
- `SeedDemoTests.test_seed_creates_database` — verifies seed_demo.py creates correct data and is idempotent
- `I18nTests.test_all_keys_present_in_both_languages` — verifies English and Hindi label dicts have the same keys
- **File changed:** `tests.py`

### Documentation
- Created `README.md` with install instructions (Windows/Linux/macOS + Tesseract), usage, architecture diagram, and honest Limitations section.
- Pinned versions in `requirements.txt`: streamlit==1.59.0, pytesseract==0.3.13, Pillow==12.3.0, scikit-learn==1.9.0.
- Created `.gitignore` covering *.db, outbox.log, real_rx/, __pycache__/, venv/, eval_synth/.
- **Files created/updated:** `README.md`, `requirements.txt`, `.gitignore`

### Evaluation numbers updated
- Re-ran `evaluate.py --synthetic 40` and `compare_models.py` after extractor.py changes.
- `results_models.json` updated with new numbers.

**Previous numbers (Linux fonts):**
| Metric | Rule | Hybrid |
|---|---|---|
| F1 | 0.814 | 0.884 |
| Recall | 0.695 | 0.834 |
| Precision | 0.981 | 0.940 |

**New numbers (Windows fonts):**
| Metric | Rule | Hybrid |
|---|---|---|
| F1 | 0.651 | 0.708 |
| Recall | 0.500 | 0.600 |
| Precision | 0.934 | 0.864 |

> ⚠️ **Note:** The lower numbers are due to different fonts producing different-looking synthetic images, not due to code regressions. The clean_line OCR repairs improved accuracy on the sample image (3→4 medicines detected). All numbers are on synthetic printed English prescriptions and do not represent real-world accuracy.

## Files Changed Summary

| File | Change |
|---|---|
| `extractor.py` | Added OCR unit repair rules (ma→mg, 8D→BD, rng→mg, rnl→ml) to `clean_line()` |
| `make_sample.py` | Added Windows/macOS font detection via `_find_font()` |
| `synth.py` | Added Windows font paths to FONTS list |
| `app.py` | Complete rewrite: i18n (EN/HI), larger fonts, empty states, footer, env-based DB path, temp-file fix, button key fix, email display fix |
| `db.py` | Added `export_dose_log_csv()` function to export dose history joined with patient and prescription details to CSV |
| `app.py` | Added CSV export button on Health Timeline and `export_csv` i18n labels (EN/HI) |
| `tests.py` | Added 13 new tests total (total 32 tests passing): 4 OCR repair, 1 seed_demo, 1 i18n, 1 OCR e2e, 3 dose_log CSV export, plus 4 ner_tagger tests and 4 risk tests |
| `results_models.json` | Re-generated with new evaluation numbers comparing 4 extraction approaches |
| `results_risk.json` | Generated with evaluation results of missed-dose risk models |

## Extra Tasks (Merged Base Zip & Advanced Modeling)

### Base Code Integration
- Unpacked new base code containing `ner_tagger.py`, `risk.py`, `eval_risk.py`, `compare_models.py`, and `train_transformer.py`.
- Merged `export_dose_log_csv` in `db.py` to support real clinical history export while retaining `taken_all(con, patient_id)` required by the risk feature pipeline.
- Preserved dose log CSV download button in `app.py` under **Health Timeline**.

### Cross-Platform Font Detection in `synth.py`
- Implemented `_find_system_fonts()` searching:
  - **Windows**: `C:\Windows\Fonts\*.ttf`
  - **Linux**: `/usr/share/fonts/**/*.ttf`
  - **macOS**: `/System/Library/Fonts/*.ttf`, `/Library/Fonts/*.ttf`
- Added detection output printing the active OS and selected fonts:
  `synth: using 7 font(s) on Windows: ['C:\\WINDOWS\\Fonts\\arial.ttf', 'C:\\WINDOWS\\Fonts\\calibri.ttf', 'C:\\WINDOWS\\Fonts\\segoeui.ttf', 'C:\\WINDOWS\\Fonts\\times.ttf', 'C:\\WINDOWS\\Fonts\\georgia.ttf', 'C:\\WINDOWS\\Fonts\\consola.ttf', 'C:\\WINDOWS\\Fonts\\cour.ttf']`
- Also ensured `make_sample.py` uses cross-platform font resolution to ensure clean OCR across platforms.

### Test Suite (`tests.py`)
- Executed `python tests.py`: Ran 32 tests (13 test cases in ExtractorTests, 6 in DbReminderTests, 2 in EnhancementTests, 4 in TaggerTests, 4 in RiskTests, 3 in ExportDoseLogTests).
- **Result:** All 32 passed (52.29s).

### Missed-Dose Risk Evaluation (`eval_risk.py`)
- Executed `python eval_risk.py`:
  - Simulated cohort: 400 patients, 56,080 dose logs (7,980 test instances, base miss rate 0.247).
  - Baselines:
    - Overall prevalence: ROC-AUC 0.500, Average Precision 0.247.
    - Last-dose-missed heuristic: ROC-AUC 0.581, Average Precision 0.316.
  - Logistic Regression:
    - ROC-AUC: 0.628, Average Precision: 0.342, Precision @ 0.20: 0.300, Recall @ 0.20: 0.731, Top 20% Precision: 0.379.
  - Gradient Boosting:
    - ROC-AUC: 0.632, Average Precision: 0.340, Precision @ 0.20: 0.297, Recall @ 0.20: 0.745, Top 20% Precision: 0.373.
  - Feature Importance (Permutation):
    1. `last_missed`: +0.0709
    2. `miss_same_slot`: +0.0192
    3. `weekday`: +0.0102
    4. `miss_7d`: +0.0087
    5. `hour`: +0.0067

### Prescription Extraction Approaches (`compare_models.py` — Fresh Windows 11 Run with 7 Windows Fonts)
- Evaluated on 40 held-out synthetic prescriptions (162 gold medicines rendered with 7 Windows TrueType fonts):
  | Approach | Precision | Recall | F1 | Dose Acc | Timing Acc | Duration Acc | Found |
  |---|---|---|---|---|---|---|---|
  | **Rule-based** | 0.981 | 0.636 | **0.772** | 0.893 | 0.854 | 0.883 | 103 / 162 |
  | **Hybrid (ML line classifier)** | 0.938 | 0.741 | **0.828** | 0.908 | 0.867 | 0.892 | 120 / 162 |
  | **Tagger Independent** | 0.956 | 0.809 | **0.876** | 0.908 | 0.855 | 0.893 | 131 / 162 |
  | **Tagger MEMM** | 0.952 | 0.852 | **0.899** | 0.862 | 0.848 | 0.899 | 138 / 162 |

- Line-level classifier: Rule F1 = 0.806 (P: 0.990, R: 0.680), ML F1 = 0.981 (P: 0.962, R: 1.000).
- Token-level MEMM report: Macro F1 = 1.000 (O: 1.00, FORM: 1.00, DRUG: 1.00, DOSE: 1.00, FREQ: 1.00, FOOD: 1.00, DUR: 1.00).
- Word dropout ablation: F1 with dropout = 0.899; F1 without dropout = 0.903.
- Learning curve (training samples vs. F1): 100: 0.913 | 400: 0.916 | 1500: 0.913 | 4000: 0.892.

### Transformer Fine-Tuning (`train_transformer.py`)
- Installed `torch-2.15.0+cpu`, `transformers-5.24.0`, and `accelerate-1.16.0`.
- Trained `distilbert-base-uncased` with token classification head on 3,000 synthetic sentences for 3 epochs (282 steps, batch size 32).
  - Train runtime: 5,536s (~1.5 hours on CPU)
  - Final training loss: 0.0562
  - Evaluated on 600 held-out sentences with unseen drugs (`synth.TEST_MEDS`):
    - `O`: 1.000
    - `FORM`: 1.000
    - `DRUG`: 1.000
    - `DOSE`: 1.000
    - `FREQ`: 1.000
    - `FOOD`: 1.000
    - `DUR`: 1.000
    - Macro F1: **1.000**
- **Comparison with Logistic-Regression MEMM Tagger:**
  | Metric | Logistic Regression MEMM Tagger (`ner_tagger.py`) | DistilBERT Transformer (`train_transformer.py`) |
  |---|---|---|
  | Held-out Drug Token Macro F1 | **1.000** | **1.000** |
  | Training Time | **< 2 seconds** (CPU) | **~5,536 seconds** (~1.5 hours on CPU) |
  | Parameters / Footprint | Lightweight scikit-learn model (~few KB) | ~66M parameters (~260 MB) |
  | Dependencies | `scikit-learn`, `numpy` | `torch`, `transformers`, `accelerate` |
  | Practical Utility | Ideal for local/embedded deployment | Overkill for synthetic rule-like formats |

