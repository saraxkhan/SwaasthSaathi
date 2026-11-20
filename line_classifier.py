"""ML line classifier: is this OCR line a medicine line?  (TF-IDF char n-grams + logistic regression)

Trained on synthetic prescription lines (seen medicines only) with OCR-style noise augmentation.
Evaluated on OCR output of images that use held-out medicine names.
"""
import random
import re
import synth
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

CONFUSIONS = {"l": "1", "1": "l", "O": "0", "0": "O", "i": "l", "m": "rn", "S": "5", "5": "S"}


def noisy(text, rng, rate=0.04):
    out = []
    for ch in text:
        out.append(CONFUSIONS[ch] if ch in CONFUSIONS and rng.random() < rate else ch)
    s = "".join(out)
    if rng.random() < 0.3:
        s += " " + "".join(rng.choice(" .:,-|ae") for _ in range(rng.randint(3, 8)))
    return s


def make_training_lines(n_prescriptions=300, seed=1):
    rng = random.Random(seed)
    X, y = [], []
    for _ in range(n_prescriptions):
        lines, meds = synth.make_prescription(rng, synth.TRAIN_MEDS)
        med_text = {m["name"] for m in meds}
        for ln in lines:
            is_med = any(name in ln for name in med_text)
            X.append(noisy(ln, rng))
            y.append(int(is_med))
    return X, y


def train(seed=1):
    X, y = make_training_lines(seed=seed)
    clf = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True, sublinear_tf=True),
                        LogisticRegression(max_iter=1000, class_weight="balanced"))
    clf.fit(X, y)
    return clf


_MODEL = None


def is_medicine_line(line: str) -> bool:
    """Callable used as line_filter in extractor.parse_prescription."""
    global _MODEL
    if _MODEL is None:
        _MODEL = train()
    return bool(_MODEL.predict([line])[0])
