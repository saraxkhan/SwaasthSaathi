"""Trained token tagger (NER) for prescription lines.

Each token of a line is labelled DRUG, DOSE, FREQ, FOOD, DUR, FORM or O.  Two models are provided:
  * independent  - logistic regression on context features of each token;
  * memm         - the same, plus the previously predicted label as a feature (greedy left-to-right
                   decoding, a maximum-entropy Markov model), so that label sequences are coherent.
Word-identity dropout during training forces the model to rely on shape, suffix and context, which is
what lets it recognise drug names it has never seen.
"""
import random
import re

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import synth
from extractor import clean_line, correct_name, parse_duration, parse_times

LABELS = ["O", "FORM", "DRUG", "DOSE", "FREQ", "FOOD", "DUR"]
TOKEN_RE = re.compile(r"[01]\s?-\s?[01]\s?-\s?[01]|\d+(?:\.\d+)?|[A-Za-z]+|\S")
CONFUSIONS = {"l": "1", "1": "l", "O": "0", "0": "O", "i": "l", "S": "5", "5": "S", "e": "c"}


def tokenize(text):
    return TOKEN_RE.findall(text)


def shape(w):
    s = re.sub(r"[A-Z]", "X", w)
    s = re.sub(r"[a-z]", "x", s)
    s = re.sub(r"\d", "d", s)
    return re.sub(r"(.)\1+", r"\1\1", s)


def token_features(toks, i, prev_label=None, drop_word=False):
    w = toks[i]
    lw = w.lower()
    f = {"bias": 1, "w": "<unk>" if drop_word else lw, "shape": shape(w), "suf2": lw[-2:], "suf3": lw[-3:],
         "suf4": lw[-4:], "pre3": lw[:3], "cap": w[:1].isupper(), "len": min(len(w), 12), "pos": min(i, 8),
         "isnum": bool(re.fullmatch(r"\d+(\.\d+)?", w))}
    for off in (-2, -1, 1, 2):
        j = i + off
        if 0 <= j < len(toks):
            f[f"w{off}"] = toks[j].lower()
            f[f"s{off}"] = shape(toks[j])
        else:
            f[f"w{off}"] = "<pad>"
    if prev_label is not None:
        f["pl"] = prev_label
    return f


# ---------- training data ----------
def _noisy_token(tok, rng, rate):
    return "".join(CONFUSIONS[c] if c in CONFUSIONS and rng.random() < rate else c for c in tok)


def labelled_line(rng, pool, noise=0.04):
    segs, truth = synth.med_segments(rng, pool)
    toks, labs = [], []
    if rng.random() < 0.8:  # list number such as "3." in front of the line
        toks += [str(rng.randint(1, 6)), "."]
        labs += ["O", "O"]
    for text, lab in segs:
        for t in tokenize(clean_line(text)):
            toks.append(_noisy_token(t, rng, noise))
            labs.append(lab if t not in {".", "-"} or lab == "FREQ" else "O")
    for _ in range(rng.choice([0, 0, 1, 2])):  # trailing OCR junk
        toks.append(rng.choice([".", ":", "a", "ee", "oe", "-"]))
        labs.append("O")
    return toks, labs, truth


def other_line(rng):
    t = rng.choice(synth.OTHER).format(p=rng.choice(["Ramesh Kumar", "Sunita Devi"]), a=rng.randint(40, 80))
    t = rng.choice([t, rng.choice(synth.DOCS), "Review after 2 weeks.", "Rx", "Follow up in 1 week."])
    toks = tokenize(clean_line(t))
    return toks, ["O"] * len(toks)


def make_dataset(n_lines, pool, seed, med_share=0.7, noise=0.04):
    rng = random.Random(seed)
    data = []
    for _ in range(n_lines):
        if rng.random() < med_share:
            toks, labs, _ = labelled_line(rng, pool, noise)
        else:
            toks, labs = other_line(rng)
        data.append((toks, labs))
    return data


# ---------- model ----------
class Tagger:
    def __init__(self, use_prev_label=True, seed=0):
        self.use_prev = use_prev_label
        self.seed = seed
        self.vec = DictVectorizer()
        self.clf = LogisticRegression(max_iter=300, C=3.0)

    def fit(self, data, word_dropout=0.3):
        rng = random.Random(self.seed)
        feats, ys = [], []
        for toks, labs in data:
            for i in range(len(toks)):
                pl = (labs[i - 1] if i else "<s>") if self.use_prev else None
                feats.append(token_features(toks, i, pl, drop_word=rng.random() < word_dropout))
                ys.append(labs[i])
        self.clf.fit(self.vec.fit_transform(feats), ys)
        return self

    def tag(self, toks):
        labs, prev = [], "<s>"
        for i in range(len(toks)):
            x = self.vec.transform([token_features(toks, i, prev if self.use_prev else None)])
            prev = self.clf.predict(x)[0]
            labs.append(prev)
        return labs


# ---------- from tags to fields ----------
def extract_fields(toks, labs):
    pick = lambda L: [t for t, l in zip(toks, labs) if l == L]
    dose_toks = pick("DOSE")
    nums = [t for t in dose_toks if re.fullmatch(r"\d+(\.\d+)?", t)]
    units = [t for t in dose_toks if t.isalpha()]
    return {"drug": " ".join(pick("DRUG")),
            "dose": f"{nums[0]} {units[0].lower()}" if nums and units else "",
            "times": parse_times(" ".join(pick("FREQ"))),
            "food": " ".join(pick("FOOD")).lower(),
            "duration_days": parse_duration(" ".join(pick("DUR")))}


def parse_medicines(text, tagger):
    """Medicine list for a block of OCR text, using the trained tagger (same dict shape as extractor)."""
    meds = []
    for raw in text.splitlines():
        toks = tokenize(clean_line(raw))
        if len(toks) < 3:
            continue
        labs = tagger.tag(toks)
        f = extract_fields(toks, labs)
        if f["drug"] and f["dose"]:
            name, known = correct_name(f["drug"])
            meds.append({"name": name, "known": known, "dose": f["dose"], "times": f["times"],
                         "food": f["food"], "duration_days": f["duration_days"], "line": raw})
    return meds


def token_report(tagger, data):
    """Per-label precision / recall / F1 over a labelled token dataset."""
    tp = {l: 0 for l in LABELS}; fp = dict(tp); fn = dict(tp)
    for toks, labs in data:
        pred = tagger.tag(toks)
        for p, g in zip(pred, labs):
            if p == g:
                tp[g] += 1
            else:
                fp[p] += 1
                fn[g] += 1
    out = {}
    for l in LABELS:
        p = tp[l] / (tp[l] + fp[l]) if tp[l] + fp[l] else 0.0
        r = tp[l] / (tp[l] + fn[l]) if tp[l] + fn[l] else 0.0
        out[l] = {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}
    out["macro_f1_entities"] = round(sum(out[l]["f1"] for l in LABELS if l != "O") / (len(LABELS) - 1), 3)
    return out


def train_default(n_lines=4000, seed=1, use_prev_label=True):
    return Tagger(use_prev_label, seed).fit(make_dataset(n_lines, synth.TRAIN_MEDS, seed))
