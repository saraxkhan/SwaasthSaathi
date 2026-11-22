"""Seed demo data for SwasthSaathi screenshots and live demos.

Usage:  python seed_demo.py

Creates demo.db with one patient, two family members, one parsed prescription
(from sample_rx.png), and some doses marked as taken.  Idempotent: safe to run
multiple times — it deletes and recreates the database each time.
"""
import os
from datetime import datetime, date, timedelta

import db
from extractor import parse_prescription
from make_sample import LINES

DB_NAME = "demo.db"


def seed():
    """Create demo.db with realistic demo data."""
    # Remove existing demo.db so the script is idempotent
    if os.path.exists(DB_NAME):
        os.remove(DB_NAME)

    con = db.connect(DB_NAME)

    # 1. Patient
    pid = db.add_patient(con, "Ramesh Kumar", 62, "RK62")

    # 2. Family members (one with email, one without)
    db.add_family_member(con, pid, "Amit Kumar", "Son", "amit.kumar@example.com")
    db.add_family_member(con, pid, "Sunita Devi", "Wife", "9876543210")

    # 3. Prescription from the sample lines (start date = today - 13 days so
    #    Omeprazole [15 days duration] triggers a refill alert within 2 days,
    #    and follow-up is due, giving active alerts on all screens)
    text = "\n".join(LINES)
    parsed = parse_prescription(text)
    start = (date.today() - timedelta(days=13)).isoformat()
    rx_id = db.save_prescription(con, pid, parsed, image_path="sample_rx.png", start=start)

    # 4. Mark some doses as taken so the reminders screen shows mixed statuses
    meds = con.execute("SELECT med_id, times FROM medicines WHERE rx_id=?", (rx_id,)).fetchall()
    today = date.today().isoformat()
    for m in meds:
        times = m["times"].split(",") if m["times"] else []
        # Mark the morning dose (08:00) as taken if it exists
        for t in times:
            if t == "08:00":
                db.mark_taken(con, m["med_id"], today, t)

    con.close()
    print(f"✓ Demo database created: {DB_NAME}")
    print(f"  Patient: Ramesh Kumar (age 62, code RK62)")
    print(f"  Family: Amit Kumar (son, amit.kumar@example.com), Sunita Devi (wife)")
    print(f"  Prescription start: {start}  (medicines: {len(parsed['medicines'])})")
    print(f"  Morning doses marked as taken for today ({today})")
    print(f"\nTo run the app with demo data:")
    print(f"  set SS_DB=demo.db")
    print(f"  streamlit run app.py")


if __name__ == "__main__":
    seed()

