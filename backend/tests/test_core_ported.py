"""Port of core OCR, parser, reminder, NER tagger, and risk tests to pytest."""
from datetime import datetime

from app.core import extractor, line_classifier, ner_tagger, notifier, reminders, risk, synth

from make_sample import LINES


def test_core_parse_prescription_and_followup():
    parsed = extractor.parse_prescription("\n".join(LINES))
    assert len(parsed["medicines"]) == 4
    assert parsed["date"] == "2026-11-12"
    assert parsed["followup_days"] == 14
    assert parsed["doctor"] == "Dr. Anil Verma"


def test_core_ml_line_classifier():
    assert line_classifier.is_medicine_line("3. Tab Nebivolol 5 mg 1-0-1 after food x 30 days")
    assert not line_classifier.is_medicine_line("Clinic: City Care, 12 Hazratganj, Lucknow")


def test_core_ner_tagger():
    tagger = ner_tagger.Tagger(True).fit(ner_tagger.make_dataset(300, synth.TRAIN_MEDS, 5))
    meds = ner_tagger.parse_medicines("3. Tab Dapagliflozin 10 mg OD x 15 days", tagger)
    assert len(meds) == 1
    assert meds[0]["dose"] == "10 mg"


def test_core_risk_features_and_prediction():
    X, y, pid = risk.make_data(120, 40, seed=4)
    tr = pid < 80
    model = risk.train_model(X[tr], y[tr])
    probs = model.predict_proba(X[~tr])[:, 1]
    assert len(probs) == int((~tr).sum())
    assert all(0.0 <= p <= 1.0 for p in probs)


def test_core_notifier_and_reminders():
    msg = notifier.build_message(
        "Ramesh",
        [{"time": "08:00", "name": "Metformin", "dose": "500 mg", "status": "missed"}],
        [],
    )
    assert msg is not None and "not medical advice" in msg
    assert reminders.adherence_percent([{"status": "taken"}, {"status": "upcoming"}]) == 100.0
    assert isinstance(datetime.now(), datetime)
