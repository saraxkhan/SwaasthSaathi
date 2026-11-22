"""Evaluate the missed-dose risk model on SIMULATED patients (split by patient). Writes results_risk.json."""
import json
import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import risk


def metrics(y, p, thr):
    pred = (p >= thr).astype(int)
    top = np.argsort(-p)[: int(0.2 * len(p))]
    return {"roc_auc": round(roc_auc_score(y, p), 3), "avg_precision": round(average_precision_score(y, p), 3),
            "brier": round(brier_score_loss(y, p), 3), "precision": round(precision_score(y, pred, zero_division=0), 3),
            "recall": round(recall_score(y, pred), 3), "precision_top20pct": round(float(y[top].mean()), 3)}


if __name__ == "__main__":
    X, y, pid = risk.make_data(400, 60, seed=11)
    rng = np.random.RandomState(0)
    ids = rng.permutation(np.unique(pid))
    tr, va, te = (np.isin(pid, ids[a:b]) for a, b in ((0, 280), (280, 340), (340, 400)))
    last = X[:, risk.FEATURES.index("last_missed")]
    res = {"n_patients": 400, "n_dose_rows": int(len(y)), "test_rows": int(te.sum()), "miss_rate": round(float(y.mean()), 3),
           "split": "by patient: 280 train / 60 validation / 60 test"}
    # baselines
    res["baseline_prevalence"] = metrics(y[te], np.full(te.sum(), y[tr].mean()), 0.5)
    res["baseline_last_dose_missed"] = metrics(y[te], 0.1 + 0.4 * last[te], 0.3)
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)).fit(X[tr], y[tr])
    gb = risk.train_model(X[tr], y[tr])
    for name, m in (("logistic_regression", lr), ("gradient_boosting", gb)):
        pv = m.predict_proba(X[va])[:, 1]
        thr = max(np.linspace(0.1, 0.6, 26), key=lambda t: (lambda pr, rc: 0 if pr + rc == 0 else 2 * pr * rc / (pr + rc))(
            precision_score(y[va], pv >= t, zero_division=0), recall_score(y[va], pv >= t)))
        res[name] = {**metrics(y[te], m.predict_proba(X[te])[:, 1], thr), "threshold_chosen_on_validation": round(float(thr), 2)}
    imp = permutation_importance(gb, X[te], y[te], n_repeats=5, random_state=0, scoring="roc_auc")
    res["permutation_importance_auc_drop"] = {f: round(float(v), 4) for f, v in sorted(zip(risk.FEATURES, imp.importances_mean), key=lambda x: -x[1])}
    json.dump(res, open("results_risk.json", "w"), indent=1)
    print(json.dumps(res, indent=1))
