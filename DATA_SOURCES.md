# DATA_SOURCES.md — Medicine Catalog & Synthetic Data Provenance

## 1. Medicine Spelling & Autocomplete Catalog (`data/medicines.json`)
- **Purpose:** Used strictly for prescription OCR spelling correction, brand-to-generic display, UI autocomplete, and neutral duplicate-ingredient notices (e.g., alerting when two lines share the same generic ingredient such as *Aspirin* / *Ecosprin*). Never used for clinical diagnosis, dosage adjustment, or medical advice.
- **Public Reference Sources:**
  - **National List of Essential Medicines (NLEM India 2022)** — Ministry of Health & Family Welfare, Government of India.
  - **Pradhan Mantri Bhartiya Janaushadhi Pariyojana (PMBJP / Jan Aushadhi)** public generic product basket.
  - **CDSCO** public approved fixed-dose combination and generic molecule lists.
- **Count:** 432 common Indian generics and brand-to-generic mappings.

## 2. Synthetic Evaluation Datasets
- **Prescription OCR Benchmark (`synth.py`, `make_sample.py`):** 100% synthetically rendered English prescriptions generated with Pillow and system fonts (`TRAIN_MEDS` vs held-out `TEST_MEDS`). No real patient prescriptions are included in the repository.
- **Missed-Dose Risk Benchmark (`risk.py`, `eval_risk.py`):** 100% synthetically simulated dose-taking histories across 400 synthetic patients. Metrics reported in `results_risk.json` do not represent real-world clinical cohorts.
