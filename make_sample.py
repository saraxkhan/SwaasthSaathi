"""Render a synthetic prescription image for testing OCR (no real patient data)."""
from PIL import Image, ImageDraw, ImageFont
import glob

LINES = [
    "Dr. Anil Verma, MD",
    "Date: 12/11/2026",
    "Patient: Ramesh Kumar   Age: 62",
    "Rx",
    "1. Tab Metformin 500 mg  1-0-1  after food  x 30 days",
    "2. Tab Telmisartan 40 mg  1-0-0  morning  x 30 days",
    "3. Cap Omeprazole 20 mg  BD  before food  x 15 days",
    "4. Tab Atorvastatin 10 mg  0-0-1  at night  x 30 days",
    "Review after 2 weeks. Get HbA1c done.",
]

def _find_font(size=30):
    """Find a usable TrueType font on Windows, Linux or macOS."""
    import glob, os, platform
    candidates = [
        "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/consola.ttf",
        "/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for f in candidates:
        if os.path.exists(f):
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                pass
    matches = glob.glob("/usr/share/fonts/**/DejaVuSans.ttf", recursive=True)
    if matches:
        try:
            return ImageFont.truetype(matches[0], size)
        except Exception:
            pass
    return ImageFont.load_default()


def make(path="sample_rx.png", lines=LINES, size=30):
    font = _find_font(size)
    img = Image.new("RGB", (1300, 80 + 60 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lines):
        d.text((40, 40 + 60 * i), t, fill="black", font=font)
    img.save(path)
    return path

if __name__ == "__main__":
    print(make())
