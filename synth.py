"""Synthetic prescription generator for evaluation (seeded, no real patient data)."""
import glob
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TRAIN_MEDS = [("Metformin", [500, 850, 1000]), ("Glimepiride", [1, 2]), ("Telmisartan", [20, 40, 80]),
              ("Amlodipine", [2.5, 5, 10]), ("Losartan", [25, 50]), ("Atorvastatin", [10, 20, 40]),
              ("Rosuvastatin", [5, 10]), ("Omeprazole", [20, 40]), ("Pantoprazole", [40]),
              ("Levothyroxine", [25, 50, 75, 100]), ("Aspirin", [75, 150]), ("Paracetamol", [500, 650]),
              ("Azithromycin", [250, 500]), ("Amoxicillin", [250, 500]), ("Cetirizine", [5, 10]),
              ("Glibenclamide", [2.5, 5]), ("Pioglitazone", [15, 30]), ("Enalapril", [2.5, 5, 10]),
              ("Lisinopril", [5, 10]), ("Carvedilol", [3.125, 6.25, 12.5]), ("Bisoprolol", [2.5, 5]),
              ("Spironolactone", [25, 50]), ("Hydrochlorothiazide", [12.5, 25]), ("Simvastatin", [10, 20]),
              ("Fenofibrate", [145, 160]), ("Esomeprazole", [20, 40]), ("Domperidone", [10]),
              ("Ondansetron", [4, 8]), ("Levocetirizine", [5]), ("Fexofenadine", [120, 180]),
              ("Cefixime", [200]), ("Ciprofloxacin", [250, 500]), ("Doxycycline", [100]),
              ("Metronidazole", [200, 400]), ("Diclofenac", [50]), ("Naproxen", [250, 500]),
              ("Methylcobalamin", [500, 1500]), ("Folic Acid", [5]), ("Diltiazem", [30, 60]),
              ("Nifedipine", [10, 20]), ("Warfarin", [1, 2, 5]), ("Salbutamol", [2, 4]), ("Prednisolone", [5, 10])]
# Held-out names never seen in training. First five are in the app's dictionary, last five are not.
TEST_MEDS = [("Montelukast", [10]), ("Metoprolol", [25, 50]), ("Atenolol", [25, 50]), ("Clopidogrel", [75]),
             ("Ramipril", [2.5, 5]), ("Nebivolol", [2.5, 5]), ("Dapagliflozin", [10]), ("Teneligliptin", [20]),
             ("Febuxostat", [40]), ("Rabeprazole", [20])]
# (written form, reminder times) pairs; the "times" must match extractor conventions.
TIMINGS = [("1-0-1", ["08:00", "21:00"]), ("1-0-0", ["08:00"]), ("0-0-1", ["21:00"]), ("1-1-1", ["08:00", "14:00", "21:00"]),
           ("BD", ["08:00", "20:00"]), ("OD", ["08:00"]), ("TDS", ["08:00", "14:00", "20:00"]), ("at night", ["21:00"])]
FOODS = ["after food", "before food", "", ""]
DURS = [("x 5 days", 5), ("x 7 days", 7), ("x 15 days", 15), ("x 30 days", 30), ("for 2 weeks", 14), ("x 4 weeks", 28)]
PREFIX = ["Tab", "Tab.", "Cap", "Cap.", "Syp", ""]
OTHER = ["Clinic: City Care, 12 Hazratganj, Lucknow", "Reg. No. 45821", "BP 130/80 mmHg   Wt 72 kg",
         "Patient: {p}   Age: {a}", "Diagnosis: Type 2 diabetes, hypertension", "Advice: low salt diet, walk daily",
         "Next visit as advised", "Signature", "Phone: 0522-4001234", "Fasting sugar 142 mg/dl"]
DOCS = ["Dr. Anil Verma, MD", "Dr. Neha Singh, MBBS", "Dr. R. K. Mishra, DM", "Dr. Sana Khan, MD"]


def _find_system_fonts():
    """Find available TrueType/OpenType fonts across Windows, Linux, and macOS."""
    import glob, os, platform
    candidates = []
    system = platform.system()

    if system == "Windows":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        fonts_dir = os.path.join(windir, "Fonts")
        for name in ["arial.ttf", "calibri.ttf", "segoeui.ttf", "times.ttf",
                     "georgia.ttf", "consola.ttf", "cour.ttf"]:
            p = os.path.join(fonts_dir, name)
            if os.path.exists(p):
                candidates.append(p)
    elif system == "Darwin":  # macOS
        for d in ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts"]:
            if os.path.exists(d):
                candidates.extend(glob.glob(f"{d}/*.ttf") + glob.glob(f"{d}/*.ttc"))
    else:  # Linux / Unix
        linux_defaults = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
        candidates = [f for f in linux_defaults if glob.glob(f)]
        if not candidates:
            candidates = glob.glob("/usr/share/fonts/**/*.ttf", recursive=True)

    # Validate that Pillow can load them
    usable = []
    for f in candidates:
        try:
            ImageFont.truetype(f, 28)
            usable.append(f)
        except Exception:
            pass
    return usable


FONTS = _find_system_fonts()
import platform
print(f"synth: using {len(FONTS)} font(s) on {platform.system()}: {FONTS}")


def med_segments(rng, pool, no_prefix_rate=0.3):
    """Return ([(text, label), ...], truth) for one medicine line, with token-level labels."""
    name, doses = rng.choice(pool)
    dose = rng.choice(doses)
    gap = rng.choice([" ", ""])
    timing, times = rng.choice(TIMINGS)
    food = rng.choice(FOODS)
    dur_s, dur = rng.choice(DURS)
    pre = "" if rng.random() < no_prefix_rate else rng.choice([p for p in PREFIX if p])
    segs = [(pre, "FORM"), (name, "DRUG"), (f"{dose:g}{gap}mg", "DOSE"), (timing, "FREQ"), (food, "FOOD"), (dur_s, "DUR")]
    truth = {"name": name, "dose": f"{dose:g} mg", "times": times, "duration_days": dur}
    return [x for x in segs if x[0]], truth


def med_line(rng, pool, no_prefix_rate=0.3):
    name, doses = rng.choice(pool)
    dose = rng.choice(doses)
    dose_s = f"{dose:g}"
    unit = "mg"
    gap = rng.choice([" ", ""])  # "500 mg" vs "500mg"
    timing, times = rng.choice(TIMINGS)
    food = rng.choice(FOODS)
    dur_s, dur = rng.choice(DURS)
    pre = "" if rng.random() < no_prefix_rate else rng.choice([p for p in PREFIX if p])
    parts = [pre, name, f"{dose_s}{gap}{unit}", timing, food, dur_s]
    text = " ".join(p for p in parts if p)
    truth = {"name": name, "dose": f"{dose_s} {unit}", "times": times, "duration_days": dur}
    return text, truth


def make_prescription(rng, pool, n_meds=None):
    n_meds = n_meds or rng.randint(3, 5)
    lines = [rng.choice(DOCS), f"Date: {rng.randint(1,28):02d}/{rng.randint(1,12):02d}/2026"]
    lines.append(OTHER[3].format(p=rng.choice(["Ramesh Kumar", "Sunita Devi", "Mohd. Arif"]), a=rng.randint(40, 80)))
    for o in rng.sample([OTHER[0], OTHER[1], OTHER[2], OTHER[4], OTHER[9]], 2):
        lines.append(o)
    lines.append("Rx")
    meds, used = [], set()
    while len(meds) < n_meds:
        t, tr = med_line(rng, pool)
        if tr["name"] in used:
            continue
        used.add(tr["name"])
        lines.append(f"{len(meds)+1}. {t}")
        meds.append(tr)
    lines.append(rng.choice(["Review after 2 weeks.", "Follow up in 1 week.", "Review after 4 weeks. Get HbA1c done."]))
    lines.append(rng.choice(OTHER[5:9]))
    return lines, meds


def render(lines, rng, path):
    if FONTS:
        font = ImageFont.truetype(rng.choice(FONTS), rng.randint(26, 34))
    else:
        font = ImageFont.load_default()
    img = Image.new("L", (1300, 90 + 58 * len(lines)), rng.randint(235, 255))
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lines):
        d.text((40, 40 + 58 * i), t, fill=rng.randint(0, 50), font=font)
    img = img.rotate(rng.uniform(-1.5, 1.5), expand=True, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0, 1.1)))
    px = img.load()
    for _ in range(int(img.width * img.height * 0.01)):  # speckle noise
        x, y = rng.randrange(img.width), rng.randrange(img.height)
        px[x, y] = rng.randint(0, 255)
    img.convert("RGB").save(path)


def make_dataset(n, seed, pool, outdir):
    import os, json
    os.makedirs(outdir, exist_ok=True)
    rng = random.Random(seed)
    truth = {}
    for i in range(n):
        lines, meds = make_prescription(rng, pool)
        p = os.path.join(outdir, f"rx_{i:03d}.png")
        render(lines, rng, p)
        truth[os.path.basename(p)] = {"medicines": meds, "lines": lines}
    json.dump(truth, open(os.path.join(outdir, "truth.json"), "w"), indent=1)
    return truth
