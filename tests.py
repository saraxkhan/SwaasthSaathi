"""Unit tests for SwasthSaathi. Run: python tests.py"""
import os, tempfile, unittest
from datetime import datetime, date, timedelta
from extractor import normalize_date
import db, reminders, notifier, risk, numpy as np
import ner_tagger as nt, synth
from extractor import clean_line
from extractor import parse_prescription, correct_name, parse_times, parse_duration, scan_prescription
from make_sample import make, LINES

TEXT = "\n".join(LINES)

class ExtractorTests(unittest.TestCase):
    def test_medicine_count(self):
        self.assertEqual(len(parse_prescription(TEXT)["medicines"]), 4)
    def test_names_and_doses(self):
        m = parse_prescription(TEXT)["medicines"]
        self.assertEqual([x["name"] for x in m], ["Metformin", "Telmisartan", "Omeprazole", "Atorvastatin"])
        self.assertEqual(m[0]["dose"], "500 mg")
    def test_timing_patterns(self):
        self.assertEqual(parse_times("1-0-1"), ["08:00", "21:00"])
        self.assertEqual(parse_times("BD"), ["08:00", "20:00"])
        self.assertEqual(parse_times("at night"), ["21:00"])
    def test_duration(self):
        self.assertEqual(parse_duration("x 30 days"), 30)
        self.assertEqual(parse_duration("for 2 weeks"), 14)
    def test_followup_and_doctor(self):
        p = parse_prescription(TEXT)
        self.assertEqual(p["followup_days"], 14)
        self.assertEqual(p["doctor"], "Dr. Anil Verma")
    def test_ocr_error_correction(self):
        self.assertEqual(correct_name("Metformln")[0], "Metformin")
        self.assertEqual(correct_name("Atorvastatln")[0], "Atorvastatin")
    def test_non_medicine_line_ignored(self):
        self.assertEqual(parse_prescription("Patient: Ramesh Kumar Age: 62 years")["medicines"], [])
    def test_ocr_end_to_end(self):
        path = make(os.path.join(tempfile.gettempdir(), "rx_test.png"))
        res = scan_prescription(path)
        self.assertEqual(len(res["medicines"]), 4)

class DbReminderTests(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")
        self.pid = db.add_patient(self.con, "Ramesh Kumar", 62, "RK62")
        db.save_prescription(self.con, self.pid, parse_prescription(TEXT), start="2026-11-12")
    def test_family_code_lookup(self):
        self.assertEqual(db.patient_by_code(self.con, "RK62")["name"], "Ramesh Kumar")
        self.assertIsNone(db.patient_by_code(self.con, "WRONG"))
    def test_schedule_and_statuses(self):
        now = datetime(2026, 11, 14, 9, 0)
        s = reminders.todays_schedule(self.con, self.pid, now)
        self.assertEqual(len(s), 6)
        self.assertEqual(sum(d["status"] == "missed" for d in s), 0 + sum(1 for d in s if d["time"] <= "06:59"))
    def test_mark_taken_and_adherence(self):
        now = datetime(2026, 11, 14, 11, 0)
        s = reminders.todays_schedule(self.con, self.pid, now)
        for d in s:
            if d["status"] == "missed":
                db.mark_taken(self.con, d["med_id"], "2026-11-14", d["time"])
        s2 = reminders.todays_schedule(self.con, self.pid, now)
        self.assertEqual(reminders.adherence_percent(s2), 100.0)
    def test_refill_alert(self):
        a = reminders.refill_alerts(self.con, self.pid, datetime(2026, 11, 25, 9, 0))
        self.assertEqual([x["name"] for x in a], ["Omeprazole"])
        self.assertEqual(reminders.refill_alerts(self.con, self.pid, datetime(2026, 11, 14)), [])
    def test_course_ended_not_scheduled(self):
        s = reminders.todays_schedule(self.con, self.pid, datetime(2027, 1, 20, 9, 0))
        self.assertEqual(s, [])

class EnhancementTests(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")
        self.pid = db.add_patient(self.con, "Ramesh Kumar", 62, "RK62")
        db.add_family_member(self.con, self.pid, "Amit", "son", "amit@example.com")
        db.add_family_member(self.con, self.pid, "Neha", "daughter", "9876543210")
        db.save_prescription(self.con, self.pid, parse_prescription(TEXT), start="2026-11-12")
    def test_clean_line_repairs_ocr_noise(self):
        self.assertIn("Dapagliflozin 10 mg", clean_line("Tab. Dapagliflozin.10 mg"))
        self.assertIn(" x 5 days", clean_line("1-0-1x5days"))
    def test_noisy_line_still_parsed(self):
        m = parse_prescription("4. Tab: Rabeprazole 20 mg ODx 4 weeks ; .")["medicines"]
        self.assertEqual(m[0]["duration_days"], 28)
        self.assertEqual(m[0]["times"], ["08:00"])
    def test_confidence_flag_present(self):
        res = scan_prescription(make(os.path.join(tempfile.gettempdir(), "rx_conf.png")))
        self.assertTrue(all("needs_check" in m and m["confidence"] is not None for m in res["medicines"]))
    def test_ml_classifier_separates_lines(self):
        from line_classifier import is_medicine_line
        self.assertTrue(is_medicine_line("3. Tab Nebivolol 5 mg 1-0-1 after food x 30 days"))
        self.assertFalse(is_medicine_line("Clinic: City Care, 12 Hazratganj, Lucknow"))
    def test_notifier_dry_run(self):
        out = os.path.join(tempfile.gettempdir(), "outbox_test.log")
        if os.path.exists(out): os.remove(out)
        sent = notifier.notify_family(self.con, self.pid, datetime(2026, 11, 25, 23, 0), True, out)
        self.assertEqual(sent, ["amit@example.com"])
        with open(out, encoding="utf-8") as f:
            self.assertIn("not medical advice", f.read())
    def test_notifier_silent_when_nothing_to_report(self):
        self.assertEqual(notifier.notify_family(self.con, self.pid, datetime(2026, 11, 12, 6, 0), True, os.devnull), [])

class TaggerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tagger = nt.Tagger(True).fit(nt.make_dataset(600, synth.TRAIN_MEDS, 5))
    def test_tokenizer_keeps_frequency_together(self):
        self.assertIn("1-0-1", nt.tokenize("Tab Metformin 500 mg 1-0-1"))
        self.assertEqual(nt.tokenize("500mg"), ["500", "mg"])
    def test_extract_fields_from_gold_labels(self):
        toks = ["Tab", "Nebivolol", "5", "mg", "1-0-1", "after", "food", "x", "30", "days"]
        labs = ["FORM", "DRUG", "DOSE", "DOSE", "FREQ", "FOOD", "FOOD", "DUR", "DUR", "DUR"]
        f = nt.extract_fields(toks, labs)
        self.assertEqual((f["drug"], f["dose"], f["duration_days"]), ("Nebivolol", "5 mg", 30))
        self.assertEqual(f["times"], ["08:00", "21:00"])
    def test_tagger_finds_unseen_drug(self):
        meds = nt.parse_medicines("3. Tab Dapagliflozin 10 mg OD x 15 days", self.tagger)
        self.assertEqual(len(meds), 1)
        self.assertEqual(meds[0]["dose"], "10 mg")
    def test_tagger_ignores_clinic_line(self):
        self.assertEqual(nt.parse_medicines("Clinic: City Care, 12 Hazratganj, Lucknow", self.tagger), [])
    def test_scan_accepts_custom_parser(self):
        res = scan_prescription(make(os.path.join(tempfile.gettempdir(), "rx_ner.png")),
                                medicine_parser=lambda text: nt.parse_medicines(text, self.tagger))
        self.assertGreaterEqual(len(res["medicines"]), 3)

class RiskTests(unittest.TestCase):
    def test_features_use_only_past_doses(self):
        day = 740000
        h = [{"day": day, "time": "08:00", "taken": False, "n_day": 2, "idx": 0},
             {"day": day, "time": "20:00", "taken": True, "n_day": 2, "idx": 1},
             {"day": day + 1, "time": "08:00", "taken": True, "n_day": 2, "idx": 0}]
        before = risk.make_features(h, 2)
        f = dict(zip(risk.FEATURES, before))
        self.assertEqual(f["last_missed"], 0)
        self.assertEqual(f["n_prior"], 2)
        h[2]["taken"] = False  # the outcome being predicted must not leak into its own features
        self.assertEqual(risk.make_features(h, 2), before)
    def test_miss_streak(self):
        h = [{"day": 740000, "time": t, "taken": False, "n_day": 3, "idx": i} for i, t in enumerate(["08:00", "14:00", "20:00"])]
        h.append({"day": 740001, "time": "08:00", "taken": True, "n_day": 3, "idx": 0})
        self.assertEqual(dict(zip(risk.FEATURES, risk.make_features(h, 3)))["miss_streak"], 3)
    def test_simulation_reproducible_and_plausible(self):
        a = risk.simulate_patient(__import__("random").Random(3)); b = risk.simulate_patient(__import__("random").Random(3))
        self.assertEqual(a, b)
        X, y, _ = risk.make_data(60, 40, seed=2)
        self.assertTrue(0.1 < y.mean() < 0.45)
    def test_model_beats_chance_on_new_patients(self):
        from sklearn.metrics import roc_auc_score
        X, y, pid = risk.make_data(150, 50, seed=4)
        tr = pid < 100
        m = risk.train_model(X[tr], y[tr])
        self.assertGreater(roc_auc_score(y[~tr], m.predict_proba(X[~tr])[:, 1]), 0.55)
    def test_schedule_with_risk_adds_fields(self):
        con = db.connect(":memory:")
        pid = db.add_patient(con, "Ramesh Kumar", 62, "RK62")
        db.save_prescription(con, pid, parse_prescription(TEXT), start="2026-11-01")
        now = datetime(2026, 11, 14, 9, 0)
        X, y, _ = risk.make_data(40, 40, seed=1)
        out = risk.schedule_with_risk(con, pid, now, risk.train_model(X, y), reminders.todays_schedule(con, pid, now))
        self.assertTrue(out and all("risk" in d and 0 <= d["risk"] <= 1 for d in out))

class ExportDoseLogTests(unittest.TestCase):
    """Tests for exporting real dose_log history to CSV."""
    def setUp(self):
        self.con = db.connect(":memory:")
        self.pid = db.add_patient(self.con, "Ramesh Kumar", 62, "RK62")
        rx_id = db.save_prescription(self.con, self.pid, parse_prescription(TEXT), image_path="sample.png", start="2026-11-12")
        meds = self.con.execute("SELECT med_id FROM medicines WHERE rx_id=?", (rx_id,)).fetchall()
        self.med_id = meds[0]["med_id"]
        db.mark_taken(self.con, self.med_id, "2026-11-14", "08:00")

    def test_export_csv_headers_and_data(self):
        csv_str = db.export_dose_log_csv(self.con, patient_id=self.pid)
        lines = csv_str.strip().split("\n")
        self.assertGreaterEqual(len(lines), 2)
        headers = lines[0].split(",")
        self.assertIn("patient_name", headers)
        self.assertIn("medicine_name", headers)
        self.assertIn("dose_time", headers)
        self.assertIn("taken", headers)
        self.assertIn("Ramesh Kumar", lines[1])
        self.assertIn("08:00", lines[1])

    def test_export_csv_file_write(self):
        out = os.path.join(tempfile.gettempdir(), "test_dose_log.csv")
        if os.path.exists(out): os.remove(out)
        db.export_dose_log_csv(self.con, path=out)
        self.assertTrue(os.path.exists(out))
        with open(out, encoding="utf-8") as f:
            content = f.read()
        self.assertIn("patient_name", content)
        self.assertIn("Ramesh Kumar", content)
        os.remove(out)

    def test_export_csv_empty_when_no_logs(self):
        con_empty = db.connect(":memory:")
        csv_str = db.export_dose_log_csv(con_empty)
        lines = csv_str.strip().split("\n")
        self.assertEqual(len(lines), 1)  # only header


class Phase0RepairTests(unittest.TestCase):
    """Tests for Phase 0 bug fixes: date normalisation, timezone, custom slots, dose states."""

    def setUp(self):
        self.con = db.connect(":memory:")
        self.pid = db.add_patient(
            self.con,
            "Sita Devi",
            68,
            "SD68",
            timezone="Asia/Kolkata",
            slot_times={0: "07:30", 1: "13:30", 2: "21:30", "evening": "19:30"},
        )

    def tearDown(self):
        self.con.close()

    def test_normalize_date_formats(self):
        self.assertEqual(normalize_date("12/03/2026"), "2026-03-12")
        self.assertEqual(normalize_date("12-03-26"), "2026-03-12")
        self.assertEqual(normalize_date("5 Jan 2026"), "2026-01-05")
        self.assertEqual(normalize_date("2026-11-12"), "2026-11-12")
        self.assertEqual(normalize_date(""), "")

    def test_followup_uses_normalized_rx_date(self):
        parsed = parse_prescription("Dr. Verma, MD\nDate: 12/03/2026\nTab Metformin 500 mg OD\nReview after 2 weeks.")
        self.assertEqual(parsed["date"], "2026-03-12")
        db.save_prescription(self.con, self.pid, parsed, start="2026-03-12")
        fu = reminders.followup_due(self.con, self.pid, datetime(2026, 3, 20, 9, 0))
        self.assertEqual(fu[0]["due_on"], "2026-03-26")
        self.assertEqual(fu[0]["days_left"], 6)

    def test_custom_slot_times_and_timezone(self):
        slots = db.get_patient_slot_times(self.con, self.pid)
        self.assertEqual(slots[0], "07:30")
        self.assertEqual(parse_times("1-0-1", slot_times=slots), ["07:30", "21:30"])
        self.assertEqual(parse_times("BD", slot_times=slots), ["07:30", "19:30"])
        now_ist = reminders.patient_now(self.con, self.pid)
        self.assertIsInstance(now_ist, datetime)

    def test_skip_snooze_undo_and_materialize_missed(self):
        parsed = parse_prescription(TEXT)
        db.save_prescription(self.con, self.pid, parsed, start="2026-11-12")
        meds = db.medicines_for_patient(self.con, self.pid)
        mid = meds[0]["med_id"]
        now = datetime(2026, 11, 14, 9, 0)
        db.mark_skipped(self.con, mid, "2026-11-14", "08:00", reason="empty stomach issue")
        s1 = reminders.todays_schedule(self.con, self.pid, now)
        self.assertTrue(any(d["med_id"] == mid and d["time"] == "08:00" and d["status"] == "skipped" for d in s1))

        db.undo_dose(self.con, mid, "2026-11-14", "08:00")
        s2 = reminders.todays_schedule(self.con, self.pid, now)
        self.assertTrue(any(d["med_id"] == mid and d["time"] == "08:00" and d["status"] == "due now" for d in s2))

        db.mark_snoozed(self.con, mid, "2026-11-14", "08:00", "2026-11-14T09:15:00")
        s3 = reminders.todays_schedule(self.con, self.pid, now)
        self.assertTrue(any(d["med_id"] == mid and d["time"] == "08:00" and d["status"] == "snoozed" for d in s3))

        missed_count = db.materialize_missed(self.con, self.pid, date(2026, 11, 13))
        self.assertGreaterEqual(missed_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
