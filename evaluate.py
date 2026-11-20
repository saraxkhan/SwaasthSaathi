"""Accuracy evaluation. 
  python evaluate.py --synthetic 40            # synthetic prescriptions (held-out medicines)
  python evaluate.py --dir my_rx/ --truth my_rx/truth.json   # your own images
truth.json format: {"file.png": {"medicines": [{"name","dose","times","duration_days"}]}}
"""
import argparse, json, os
from extractor import scan_prescription
import synth


def score(truth, results):
    tp = fp = fn = 0
    dose_ok = time_ok = dur_ok = 0
    for fname, t in truth.items():
        want = {m["name"].lower(): m for m in t["medicines"]}
        got = {m["name"].lower(): m for m in results[fname]["medicines"]}
        for name, w in want.items():
            g = got.get(name)
            if g is None:
                fn += 1
                continue
            tp += 1
            dose_ok += g["dose"] == w["dose"]
            time_ok += g["times"] == w["times"]
            dur_ok += g["duration_days"] == w["duration_days"]
        fp += len([n for n in got if n not in want])
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"true_medicines": tp + fn, "found": tp, "false_positives": fp,
            "precision": round(p, 3), "recall": round(r, 3),
            "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
            "dose_accuracy": round(dose_ok / tp, 3) if tp else 0.0,
            "timing_accuracy": round(time_ok / tp, 3) if tp else 0.0,
            "duration_accuracy": round(dur_ok / tp, 3) if tp else 0.0}


def run(folder, truth, line_filter=None):
    return {f: scan_prescription(os.path.join(folder, f), line_filter) for f in truth}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=int)
    ap.add_argument("--dir")
    ap.add_argument("--truth")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    if a.synthetic:
        folder = "eval_synth"
        truth = synth.make_dataset(a.synthetic, a.seed, synth.TEST_MEDS, folder)
    else:
        folder, truth = a.dir, json.load(open(a.truth))
    res = run(folder, truth)
    print(json.dumps(score(truth, res), indent=1))
