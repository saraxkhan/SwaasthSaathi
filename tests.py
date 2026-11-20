"""Unit tests for SwasthSaathi. Run: python tests.py"""
import os, tempfile, unittest
from datetime import datetime
import db, reminders, notifier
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
        self.assertIn("not medical advice", open(out).read())
    def test_notifier_silent_when_nothing_to_report(self):
        self.assertEqual(notifier.notify_family(self.con, self.pid, datetime(2026, 11, 12, 6, 0), True, os.devnull), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
