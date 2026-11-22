"""Compare extraction approaches on OCR output of 40 held-out synthetic prescriptions.

Approaches: rule-based; hybrid (ML line classifier + regex fields); trained token tagger
(independent and MEMM).  Also: word-dropout ablation and a training-size learning curve.
OCR is run once and cached, so every approach reads exactly the same text.
Writes results_models.json.
"""
import json, os
from PIL import Image
import evaluate, synth
from extractor import ocr_image, parse_prescription
from line_classifier import is_medicine_line
import ner_tagger as nt


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


def line_level(truth, texts):
    c = {"rule": [0, 0, 0], "ml": [0, 0, 0]}
    for fname, t in truth.items():
        names = [m["name"].lower() for m in t["medicines"]]
        for ln in texts[fname].splitlines():
            if len(ln.strip()) < 4:
                continue
            actual = any(n[:5] in ln.lower() for n in names)
            for key, pred in (("rule", bool(parse_prescription(ln)["medicines"])), ("ml", is_medicine_line(ln))):
                c[key][0] += pred and actual
                c[key][1] += pred and not actual
                c[key][2] += (not pred) and actual
    return {k: prf(*v) for k, v in c.items()}


def field(truth, texts, fn):
    return evaluate.score(truth, {f: {"medicines": fn(texts[f])} for f in truth})


if __name__ == "__main__":
    truth = synth.make_dataset(40, 7, synth.TEST_MEDS, "eval_synth")
    texts = {f: ocr_image(Image.open(os.path.join("eval_synth", f))) for f in truth}
    train = nt.make_dataset(4000, synth.TRAIN_MEDS, 1)
    heldout_tokens = nt.make_dataset(800, synth.TEST_MEDS, 99)
    indep, memm = nt.Tagger(False).fit(train), nt.Tagger(True).fit(train)
    out = {
        "line_level": line_level(truth, texts),
        "field_rule": field(truth, texts, lambda t: parse_prescription(t)["medicines"]),
        "field_hybrid": field(truth, texts, lambda t: parse_prescription(t, is_medicine_line)["medicines"]),
        "field_tagger_independent": field(truth, texts, lambda t: nt.parse_medicines(t, indep)),
        "field_tagger_memm": field(truth, texts, lambda t: nt.parse_medicines(t, memm)),
        "token_level_memm": nt.token_report(memm, heldout_tokens),
        "token_level_independent_macro_f1": nt.token_report(indep, heldout_tokens)["macro_f1_entities"],
    }
    nodrop = nt.Tagger(True).fit(train, word_dropout=0.0)
    out["ablation_no_word_dropout"] = field(truth, texts, lambda t: nt.parse_medicines(t, nodrop))
    curve = {}
    for n in (100, 400, 1500, 4000):
        tg = nt.Tagger(True).fit(nt.make_dataset(n, synth.TRAIN_MEDS, 3))
        curve[str(n)] = field(truth, texts, lambda t: nt.parse_medicines(t, tg))["f1"]
    out["learning_curve_f1"] = curve
    json.dump(out, open("results_models.json", "w"), indent=1)
    summary = {k: (v["f1"] if isinstance(v, dict) and "f1" in v else v) for k, v in out.items() if k.startswith("field")}
    print(json.dumps(summary, indent=1)); print("line_level", out["line_level"]); print("curve", curve)
    print({k: out[k]["found"] for k in out if k.startswith("field")})
