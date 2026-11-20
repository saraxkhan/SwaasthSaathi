"""Synthetic prescription generator for evaluation (seeded, no real patient data)."""
import glob
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TRAIN_MEDS = [("Metformin", [500, 850, 1000]), ("Glimepiride", [1, 2]), ("Telmisartan", [20, 40, 80]),
              ("Amlodipine", [2.5, 5, 10]), ("Losartan", [25, 50]), ("Atorvastatin", [10, 20, 40]),
              ("Rosuvastatin", [5, 10]), ("Omeprazole", [20, 40]), ("Pantoprazole", [40]),
              ("Levothyroxine", [25, 50, 75, 100]), ("Aspirin", [75, 150]), ("Paracetamol", [500, 650]),
              ("Azithromycin", [250, 500]), ("Amoxicillin", [250, 500]), ("Cetirizine", [5, 10])]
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
FONTS = [f for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
                     "/usr/share/fonts/truetype/freefont/FreeSans.ttf"] if glob.glob(f)]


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
    font = ImageFont.truetype(rng.choice(FONTS), rng.randint(26, 34))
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
