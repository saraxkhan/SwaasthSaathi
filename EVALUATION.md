# Evaluation Methodology (`EVALUATION.md`)

> **Important:** All extraction and missed-dose risk metrics reported in this repository are measured strictly on **synthetic printed English prescriptions** and **simulated adherence histories**. They must **never** be presented as real-world clinical accuracy.

## Scripts
- `python evaluate.py --synthetic 40`: Generates 40 synthetic prescription images from held-out drug names (`synth.TEST_MEDS`) using cross-platform TrueType system fonts and scores rule-based extraction.
- `python compare_models.py`: Runs Tesseract OCR once per generated image and compares Rule-based, Hybrid ML line classifier, Independent NER tagger, and Greedy MEMM NER tagger (`results_models.json`).
- `python eval_risk.py`: Simulates 400 synthetic patient histories (split 280 train / 60 val / 60 test by patient) and evaluates Logistic Regression & Gradient Boosting against prevalence and last-dose-missed heuristics (`results_risk.json`).
- `python evaluate.py --dir real_rx --truth real_rx/truth.json`: Supported when you supply your own locally held prescription images (gitignored under `real_rx/`).
