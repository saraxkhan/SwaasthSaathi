"""Prescription OCR, image upload hardening, and extraction services."""
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from app.config import get_settings
from app.core import extractor, line_classifier, ner_tagger

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_IMAGE_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"RIFF": "image/webp",
}

_NER_TAGGER = None
_NER_LOCK = threading.Lock()


def get_ner_tagger():
    global _NER_TAGGER
    with _NER_LOCK:
        if _NER_TAGGER is None:
            _NER_TAGGER = ner_tagger.train_default()
        return _NER_TAGGER


def sniff_mime(data: bytes) -> str:
    """Validate image bytes by magic header, not just filename extension."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF"):
        return "application/pdf"
    raise ValueError("Unsupported file format. Please upload a PNG, JPEG, or WEBP image.")


def harden_and_save_image(data: bytes, subdir: str = "scans") -> tuple[str, str]:
    """Validate <=10 MB, sniff MIME, strip EXIF via Pillow re-encode, and store outside web root."""
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded image must be between 1 byte and 10 MB.")
    mime = sniff_mime(data)
    if mime == "application/pdf":
        raise ValueError("Please upload an image (PNG/JPEG/WEBP) for prescription scanning.")

    from io import BytesIO

    img = Image.open(BytesIO(data))
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max(img.size) > 2200:
        img.thumbnail((2200, 2200), Image.Resampling.LANCZOS)

    settings = get_settings()
    target_dir = Path(settings.upload_dir) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"{uuid.uuid4().hex}.png"
    # Saving fresh PNG without exif/info strips GPS and camera metadata
    img.save(out_path, format="PNG", optimize=True)
    return str(out_path), "image/png"


def extract_word_boxes(image_path: str) -> list[dict[str, Any]]:
    """Return scaled Tesseract word bounding boxes (0..1 normalised coordinates)."""
    if getattr(extractor, "pytesseract", None) is None:
        return []
    try:
        orig = Image.open(image_path)
        prep = extractor.preprocess(orig)
        pw, ph = prep.size
        d = extractor.pytesseract.image_to_data(
            prep, config="--psm 6", output_type=extractor.pytesseract.Output.DICT
        )
        boxes = []
        for i, word in enumerate(d.get("text", [])):
            w = (word or "").strip()
            if not w:
                continue
            conf = float(d["conf"][i])
            if conf < 0:
                continue
            boxes.append(
                {
                    "text": w,
                    "conf": round(conf, 1),
                    "x": round(d["left"][i] / max(pw, 1), 4),
                    "y": round(d["top"][i] / max(ph, 1), 4),
                    "w": round(d["width"][i] / max(pw, 1), 4),
                    "h": round(d["height"][i] / max(ph, 1), 4),
                    "line_num": int(d["line_num"][i]),
                }
            )
        return boxes
    except Exception:
        return []


def run_ocr_pipeline(
    image_path: str,
    mode: str = "rules",
    slot_times: dict[Any, str] | None = None,
) -> dict[str, Any]:
    """Run Tesseract OCR + chosen parser (`rules`, `hybrid`, `ner`) without logging PHI."""
    line_filter = None
    medicine_parser = None
    normalized_mode = (mode or "rules").lower()
    if normalized_mode == "hybrid":
        line_filter = line_classifier.is_medicine_line
    elif normalized_mode == "ner":
        tagger = get_ner_tagger()
        medicine_parser = lambda text: ner_tagger.parse_medicines(text, tagger)

    parsed = extractor.scan_prescription(
        image_path,
        line_filter=line_filter,
        medicine_parser=medicine_parser,
    )
    if slot_times and normalized_mode != "ner":
        reparsed = extractor.parse_prescription(
            parsed["raw_text"], line_filter=line_filter, slot_times=slot_times
        )
        # Preserve confidence and needs_check from scan_prescription
        by_line = {m.get("line"): m for m in parsed.get("medicines", [])}
        merged = []
        for m in reparsed["medicines"]:
            prev = by_line.get(m.get("line"), {})
            merged.append(
                {
                    **m,
                    "confidence": prev.get("confidence"),
                    "needs_check": prev.get(
                        "needs_check",
                        (not m["known"])
                        or (
                            prev.get("confidence") is not None
                            and prev.get("confidence") < extractor.LOW_CONF
                        ),
                    ),
                }
            )
        parsed["medicines"] = merged
        if reparsed.get("date"):
            parsed["date"] = reparsed["date"]

    word_boxes = extract_word_boxes(image_path)
    return {
        "raw_text": parsed.get("raw_text", ""),
        "doctor": parsed.get("doctor", ""),
        "rx_date": parsed.get("date", ""),
        "followup_days": parsed.get("followup_days"),
        "medicines": parsed.get("medicines", []),
        "word_boxes": word_boxes,
    }


def safe_remove_file(path: str | None) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def parse_slot_times(slot_json: str | None) -> dict[Any, str] | None:
    if not slot_json:
        return None
    raw = json.loads(slot_json)
    return {(int(k) if k.isdigit() else k): v for k, v in raw.items()}
