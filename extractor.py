"""Prescription text extraction for SwasthSaathi (OCR + rule-based NLP)."""

import difflib
import re
from datetime import datetime

from PIL import Image, ImageOps

try:
    import pytesseract
except ImportError:  # OCR is optional when text is supplied directly
    pytesseract = None

KNOWN_MEDICINES = [
    "metformin",
    "glimepiride",
    "telmisartan",
    "amlodipine",
    "losartan",
    "atorvastatin",
    "rosuvastatin",
    "omeprazole",
    "pantoprazole",
    "levothyroxine",
    "aspirin",
    "clopidogrel",
    "paracetamol",
    "azithromycin",
    "amoxicillin",
    "cetirizine",
    "montelukast",
    "ranitidine",
    "metoprolol",
    "atenolol",
    "insulin",
    "gliclazide",
    "vildagliptin",
    "sitagliptin",
    "ramipril",
    "furosemide",
    "ecosprin",
    "calcium",
    "vitamin d3",
    "ibuprofen",
]
FORM_PREFIX = r"(?:tab(?:let)?|cap(?:sule)?|syp|syrup|inj|injection)\.?"
SLOT_TIMES = {0: "08:00", 1: "14:00", 2: "21:00"}
ABBREV = {
    "od": ["08:00"],
    "bd": ["08:00", "20:00"],
    "bid": ["08:00", "20:00"],
    "tds": ["08:00", "14:00", "20:00"],
    "tid": ["08:00", "14:00", "20:00"],
    "qid": ["07:00", "12:00", "17:00", "22:00"],
    "hs": ["21:00"],
    "once daily": ["08:00"],
    "twice daily": ["08:00", "20:00"],
    "thrice daily": ["08:00", "14:00", "20:00"],
}


def normalize_date(raw: str) -> str:
    """Normalise Indian/ISO prescription dates (dd/mm/yyyy, dd-mm-yy, dd Mon yyyy) to YYYY-MM-DD."""
    s = (raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"\s+", " ", s)
    for fmt in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%d %b %Y",
        "%d %B %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d %b %y",
    ):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def preprocess(img: Image.Image) -> Image.Image:
    """Grayscale, upscale and binarise to improve OCR accuracy."""
    g = ImageOps.grayscale(img)
    g = ImageOps.autocontrast(g)
    if g.width < 1600:
        f = 1600 / g.width
        g = g.resize((int(g.width * f), int(g.height * f)), Image.LANCZOS)
    return g.point(lambda p: 255 if p > 150 else 0)


def _ocr_lang() -> str:
    """Use eng+hin when Hindi tessdata is installed, otherwise eng."""
    if pytesseract is None:
        return "eng"
    try:
        langs = set(pytesseract.get_languages(config=""))
        if "hin" in langs:
            return "eng+hin"
    except Exception:
        pass
    return "eng"


def ocr_image(img: Image.Image) -> str:
    if pytesseract is None:
        raise RuntimeError("pytesseract is not installed")
    return pytesseract.image_to_string(preprocess(img), lang=_ocr_lang(), config="--psm 6")


def correct_name(name: str):
    """Fix OCR spelling mistakes by fuzzy-matching against known medicines."""
    key = name.strip().lower()
    m = difflib.get_close_matches(key, KNOWN_MEDICINES, n=1, cutoff=0.78)
    return (m[0].title(), True) if m else (name.strip().title(), False)


def parse_times(line: str, slot_times=None):
    """Extract scheduled HH:MM dose times using optional per-patient slot_times overrides."""
    slots = {**SLOT_TIMES, **(slot_times or {})}
    morning = slots.get(0, "08:00")
    afternoon = slots.get(1, "14:00")
    night = slots.get(2, "21:00")
    evening = slots.get("evening", "20:00")
    low = line.lower()
    m = re.search(r"\b([01])\s*[-–]\s*([01])\s*[-–]\s*([01])\b", low)
    if m:
        return [slots[i] for i in range(3) if m.group(i + 1) == "1"]
    custom_abbrev = {
        "od": [morning],
        "bd": [morning, evening],
        "bid": [morning, evening],
        "tds": [morning, afternoon, evening],
        "tid": [morning, afternoon, evening],
        "qid": ABBREV["qid"],
        "hs": [night],
        "once daily": [morning],
        "twice daily": [morning, evening],
        "thrice daily": [morning, afternoon, evening],
    }
    for key in sorted(custom_abbrev, key=len, reverse=True):
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            return custom_abbrev[key]
    if "night" in low or "रात" in low:
        return [night]
    if "morning" in low or "सुबह" in low:
        return [morning]
    if "afternoon" in low or "दोपहर" in low:
        return [afternoon]
    if "evening" in low or "शाम" in low:
        return [evening]
    return []


def parse_duration(line: str):
    m = re.search(r"(?:[x×]|for)\s*(\d+)\s*(days?|d|weeks?|w)\b", line.lower())
    if not m:
        return None
    n = int(m.group(1))
    return n * 7 if m.group(2).startswith("w") else n


def parse_food(line: str) -> str:
    low = line.lower()
    for k in ("after food", "before food", "with food", "empty stomach"):
        if k in low:
            return k
    return ""


DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
HINDI_PHRASES = (
    ("खाने के बाद", "after food"),
    ("खाने से पहले", "before food"),
    ("खाली पेट", "empty stomach"),
    ("दिन में दो बार", "BD"),
    ("दिन में तीन बार", "TDS"),
    ("सुबह", "morning"),
    ("दोपहर", "afternoon"),
    ("शाम", "evening"),
    ("रात", "at night"),
    ("सप्ताह", "weeks"),
    ("हफ्ते", "weeks"),
    ("दिन", "days"),
)


def clean_line(line: str) -> str:
    """Repair common OCR noise and normalise Hindi Devanagari digits/timings before parsing."""
    t = line.translate(DEVANAGARI_DIGITS)
    for hi_phrase, en_phrase in HINDI_PHRASES:
        t = t.replace(hi_phrase, f" {en_phrase} ")
    t = re.sub(r"[^\w\s.\-/×]", " ", t)  # drop stray symbols such as : ! |
    t = re.sub(r"(?<=[A-Za-z])\.(?=\d)", " ", t)  # 'Dapagliflozin.10' -> 'Dapagliflozin 10'
    t = re.sub(r"(?<=[A-Za-z0-9])x(?=\s*\d)", " x ", t)  # '1-0-1x5days' -> '1-0-1 x 5days'
    t = re.sub(r"(\d)\s*[.\-]\s*(?=(?:days?|weeks?)\b)", r"\1 ", t, flags=re.I)  # '30.days'
    t = re.sub(r"(\d)(days?|weeks?)\b", r"\1 \2", t, flags=re.I)  # '5days'
    # OCR unit repair: 'ma' or 'rng' -> 'mg', 'rnl' -> 'ml', '8D' -> 'BD'
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s*(?:ma|rng)\b", r"\1 mg", t)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s*rnl\b", r"\1 ml", t)
    t = re.sub(r"\b8D\b", "BD", t)
    return re.sub(r"\s+", " ", t).strip()


def parse_prescription(text: str, line_filter=None, slot_times=None) -> dict:
    """Return doctor, date, follow-up and the list of medicines found.

    line_filter: optional callable(line)->bool (e.g. the ML line classifier). When given,
    it decides which lines are medicine lines; regexes then extract the fields.
    """
    result = {"doctor": "", "date": "", "followup_days": None, "medicines": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        dm = re.match(r"(dr\.?\s+[a-z .]+?)(?:,|$)", low)
        if dm and not result["doctor"]:
            result["doctor"] = line.split(",")[0].strip()
        dt = re.search(
            r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})",
            line,
        )
        if dt and "date" in low and not result["date"]:
            result["date"] = normalize_date(dt.group(1)) or dt.group(1)
        fu = re.search(r"(?:review|follow[- ]?up)\D{0,12}(\d+)\s*(days?|weeks?)", low)
        if fu:
            n = int(fu.group(1))
            result["followup_days"] = n * 7 if fu.group(2).startswith("week") else n
            continue
        raw_line, line = line, clean_line(line)
        mm = re.search(
            r"(?:^|\s)(?:\d+[.)]?\s*)?(?:("
            + FORM_PREFIX
            + r")\s+)?([A-Za-z][A-Za-z\-]*(?: [A-Za-z][A-Za-z\-]*)*?)\s*(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu)\b",
            line,
            re.I,
        )
        if not mm:
            continue
        name, known = correct_name(mm.group(2))
        if line_filter is not None:
            if not line_filter(line):
                continue
        elif not mm.group(1) and not known:
            continue  # not a medicine line
        result["medicines"].append(
            {
                "name": name,
                "known": known,
                "dose": f"{mm.group(3)} {mm.group(4).lower()}",
                "times": parse_times(line, slot_times=slot_times),
                "food": parse_food(line),
                "duration_days": parse_duration(line),
                "line": raw_line,
            }
        )
    return result


LOW_CONF = 70  # mean word confidence (0-100) below which a field is flagged


def ocr_lines_with_confidence(img: Image.Image):
    """Return [(line_text, mean_word_confidence)] using Tesseract word confidences."""
    if pytesseract is None:
        raise RuntimeError("pytesseract is not installed")
    d = pytesseract.image_to_data(
        preprocess(img), lang=_ocr_lang(), config="--psm 6", output_type=pytesseract.Output.DICT
    )
    lines = {}
    for i, w in enumerate(d["text"]):
        if not w.strip():
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        conf = float(d["conf"][i])
        if conf < 0:
            continue
        lines.setdefault(key, []).append((w, conf))
    out = []
    for key in sorted(lines):
        words = lines[key]
        out.append((" ".join(w for w, _ in words), sum(c for _, c in words) / len(words)))
    return out


def scan_prescription(path: str, line_filter=None, medicine_parser=None) -> dict:
    """OCR an image, parse it, and flag medicines that need the user's attention."""
    lines = ocr_lines_with_confidence(Image.open(path))
    text = "\n".join(t for t, _ in lines)
    out = parse_prescription(text, line_filter)
    if medicine_parser is not None:  # e.g. the trained token tagger
        out["medicines"] = medicine_parser(text)
    out["raw_text"] = text
    for m in out["medicines"]:
        confs = [
            c for t, c in lines if m["line"].split()[0:1] and m["name"].split()[0].lower()[:4] in t.lower()
        ]
        m["confidence"] = round(min(confs), 1) if confs else None
        m["needs_check"] = (not m["known"]) or (m["confidence"] is not None and m["confidence"] < LOW_CONF)
    return out
