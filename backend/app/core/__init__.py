"""Core module bridge re-exporting SwasthSaathi's Python OCR/ML/reminder modules."""
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import db as legacy_db  # noqa: E402
import extractor  # noqa: E402
import line_classifier  # noqa: E402
import ner_tagger  # noqa: E402
import notifier  # noqa: E402
import reminders  # noqa: E402
import risk  # noqa: E402
import synth  # noqa: E402

if os.environ.get("TESSERACT_CMD") and getattr(extractor, "pytesseract", None):
    extractor.pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]

__all__ = [
    "extractor",
    "line_classifier",
    "ner_tagger",
    "risk",
    "reminders",
    "notifier",
    "legacy_db",
    "synth",
]
