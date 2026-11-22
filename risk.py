"""Missed-dose risk predictor.

For every upcoming dose it estimates the probability that the patient will NOT confirm it, from the
patient's own recent history and the time of day.  High-risk doses get an extra nudge in the app.

A "history" is a chronological list of dose slots: {"day": date ordinal, "time": "HH:MM",
"taken": bool, "n_day": doses that day, "idx": position in the day}.  The same feature function is used for
training (on simulated histories) and for serving (on histories rebuilt from the dose_log table).
"""
import random
from datetime import date, datetime, timedelta

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import db

PRIOR = 0.15  # population miss rate used when a patient has little history
FEATURES = ["hour", "weekday", "is_weekend", "n_day", "idx", "miss_7d", "miss_same_slot",
            "last_missed", "miss_streak", "n_prior", "history_days"]
HIGH_RISK = 0.30


def hour_of(t):
    h, m = t.split(":")
    return int(h) + int(m) / 60


def make_features(history, i):
    """Feature vector for history[i], using only the doses before it."""
    cur, prior = history[i], history[:i]
    wd = date.fromordinal(cur["day"]).weekday()
    last7 = [d for d in prior if cur["day"] - d["day"] <= 7]
    slot = [d for d in prior if cur["day"] - d["day"] <= 21 and abs(hour_of(d["time"]) - hour_of(cur["time"])) < 1.5]
    streak = 0
    for d in reversed(prior):
        if d["taken"]:
            break
        streak += 1
    return [hour_of(cur["time"]), wd, int(wd >= 5), cur["n_day"], cur["idx"],
            np.mean([not d["taken"] for d in last7]) if len(last7) >= 3 else PRIOR,
            np.mean([not d["taken"] for d in slot]) if len(slot) >= 2 else PRIOR,
            int(bool(prior) and not prior[-1]["taken"]), streak, min(len(prior), 100),
            (cur["day"] - prior[0]["day"]) if prior else 0]


# ---------- simulator (synthetic patients) ----------
SLOT_SETS = {1: [["08:00"], ["21:00"], ["09:00"]], 2: [["08:00", "20:00"], ["08:00", "21:00"]],
             3: [["08:00", "14:00", "20:00"]], 4: [["07:00", "12:00", "17:00", "22:00"]]}


def simulate_patient(rng, days=60):
    """One synthetic patient whose forgetting depends on time of day, weekends, workload, busy spells
    and momentum (a miss makes the next miss more likely)."""
    base = rng.betavariate(2, 16)
    night, mid, early = rng.uniform(0, .15), rng.uniform(0, .08), rng.uniform(0, .05)
    weekend, momentum = rng.uniform(0, .12), rng.uniform(.05, .20)
    slots = SLOT_SETS[rng.choice([1, 2, 2, 3, 4])]
    slots = rng.choice(slots) if isinstance(slots[0], list) else slots
    start = date(2026, 1, 1).toordinal() + rng.randint(0, 200)
    busy = set()
    for _ in range(2):
        s0 = rng.randint(0, days - 5)
        busy.update(range(s0, s0 + rng.randint(3, 5)))
    hist, last = [], False
    for d in range(days):
        for k, t in enumerate(slots):
            h = hour_of(t)
            p = base + (night if h >= 20 else 0) + (mid if 12 <= h < 16 else 0) + (early if h < 8.5 else 0)
            p += weekend * (date.fromordinal(start + d).weekday() >= 5) + 0.015 * (len(slots) - 1)
            p += 0.15 * (d in busy) + momentum * last
            missed = rng.random() < min(max(p, 0.01), 0.95)
            hist.append({"day": start + d, "time": t, "taken": not missed, "n_day": len(slots), "idx": k})
            last = missed
    return hist


def dataset_from_histories(histories, skip_first=5):
    X, y, pid = [], [], []
    for p, h in enumerate(histories):
        for i in range(skip_first, len(h)):
            X.append(make_features(h, i))
            y.append(int(not h[i]["taken"]))
            pid.append(p)
    return np.array(X, float), np.array(y), np.array(pid)


def make_data(n_patients=400, days=60, seed=11):
    rng = random.Random(seed)
    return dataset_from_histories([simulate_patient(rng, days) for _ in range(n_patients)])


def train_model(X, y, seed=0):
    return HistGradientBoostingClassifier(max_depth=4, learning_rate=0.08, max_iter=200, random_state=seed).fit(X, y)


def train_default(n_patients=300, seed=11):
    X, y, _ = make_data(n_patients, seed=seed)
    return train_model(X, y)


# ---------- serving: rebuild history from the database ----------
def build_history(con, patient_id, now, days_back=21):
    """Dose slots of the last days_back days up to the end of today, with taken flags from dose_log."""
    meds = db.medicines_for_patient(con, patient_id)
    taken = db.taken_all(con, patient_id)
    hist = []
    for off in range(days_back, -1, -1):
        d = now.date() - timedelta(days=off)
        by_time = {}
        for m in meds:
            if not m["times"]:
                continue
            start = date.fromisoformat(m["start_date"])
            if not (start <= d < start + timedelta(days=m["duration_days"] or 3650)):
                continue
            for t in m["times"].split(","):
                by_time.setdefault(t, []).append(m["med_id"])
        for k, t in enumerate(sorted(by_time)):
            ok = all((mid, d.isoformat(), t) in taken for mid in by_time[t])
            hist.append({"day": d.toordinal(), "time": t, "taken": ok, "n_day": len(by_time), "idx": k})
    return hist


def schedule_with_risk(con, patient_id, now, model, schedule):
    """Add a 'risk' (0-1) and 'high_risk' flag to every dose of today's schedule."""
    hist = build_history(con, patient_id, now)
    pos = {(h["day"], h["time"]): i for i, h in enumerate(hist)}
    out = []
    for dose in schedule:
        i = pos.get((now.date().toordinal(), dose["time"]))
        risk = None
        if i is not None:
            risk = float(model.predict_proba(np.array([make_features(hist, i)], float))[0, 1])
        out.append({**dose, "risk": None if risk is None else round(risk, 3),
                    "high_risk": risk is not None and risk >= HIGH_RISK and dose["status"] != "taken"})
    return out
