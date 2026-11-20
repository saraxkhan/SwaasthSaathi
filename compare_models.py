"""Compare line-detection approaches on OCR output of held-out synthetic prescriptions:
rule-based (dictionary + form prefix), ML classifier alone, and hybrid (ML decides the line, regex extracts fields)."""
import json
import evaluate, synth
from extractor import parse_prescription
from line_classifier import is_medicine_line


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return round(p, 3), round(r, 3), round(2 * p * r / (p + r), 3) if p + r else 0.0


def line_level(truth, results):
    """Line-level detection of medicine lines in the raw OCR text."""
    out = {"rule": [0, 0, 0], "ml": [0, 0, 0]}
    for fname, t in truth.items():
        names = [m["name"].lower() for m in t["medicines"]]
        for ln in results[fname]["raw_text"].splitlines():
            if len(ln.strip()) < 4:
                continue
            actual = any(n[:5] in ln.lower() for n in names)
            rule = bool(parse_prescription(ln)["medicines"])
            ml = is_medicine_line(ln)
            for key, pred in (("rule", rule), ("ml", ml)):
                out[key][0] += pred and actual
                out[key][1] += pred and not actual
                out[key][2] += (not pred) and actual
    return {k: dict(zip(("precision", "recall", "f1"), prf(*v))) for k, v in out.items()}


if __name__ == "__main__":
    truth = synth.make_dataset(40, 7, synth.TEST_MEDS, "eval_synth")
    res = evaluate.run("eval_synth", truth)
    rule_fields = evaluate.score(truth, res)
    hyb_res = evaluate.run("eval_synth", truth, line_filter=is_medicine_line)
    hybrid_fields = evaluate.score(truth, hyb_res)
    out = {"line_level": line_level(truth, res), "field_rule": rule_fields, "field_hybrid": hybrid_fields}
    json.dump(out, open("results_models.json", "w"), indent=1)
    print(json.dumps(out, indent=1))
