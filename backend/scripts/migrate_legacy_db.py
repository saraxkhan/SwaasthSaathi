"""Migrate data from legacy SQLite swasthsaathi.db / demo.db into the FastAPI schema."""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import extractor  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402
from app.models import CareLink, DoseEvent, Medicine, Patient, Prescription, User  # noqa: E402


def migrate(legacy_db_path: str, owner_email: str = "migrated@swasthsaathi.local") -> dict[str, int]:
    init_db()
    src = sqlite3.connect(legacy_db_path)
    src.row_factory = sqlite3.Row
    dst = SessionLocal()
    counts = {"patients": 0, "prescriptions": 0, "medicines": 0, "dose_events": 0}
    try:
        owner = dst.query(User).filter(User.email == owner_email).first()
        if not owner:
            owner = User(email=owner_email, full_name="Migrated Owner", is_active=True)
            dst.add(owner)
            dst.flush()

        for p_row in src.execute("SELECT * FROM patients").fetchall():
            existing = dst.query(Patient).filter(Patient.legacy_patient_id == p_row["patient_id"]).first()
            if existing:
                continue
            p_cols = p_row.keys()
            tz = p_row["timezone"] if "timezone" in p_cols and p_row["timezone"] else "Asia/Kolkata"
            slots = p_row["slot_times_json"] if "slot_times_json" in p_cols else None
            patient = Patient(
                legacy_patient_id=p_row["patient_id"],
                name=p_row["name"],
                age=p_row["age"],
                family_code=p_row["family_code"],
                timezone=tz,
                slot_times_json=slots,
            )
            dst.add(patient)
            dst.flush()
            dst.add(CareLink(user_id=owner.id, patient_id=patient.id, role="owner"))
            counts["patients"] += 1

            for r_row in src.execute(
                "SELECT * FROM prescriptions WHERE patient_id=?", (p_row["patient_id"],)
            ).fetchall():
                rx = Prescription(
                    patient_id=patient.id,
                    doctor=r_row["doctor"],
                    rx_date=extractor.normalize_date(r_row["rx_date"] or "") or (r_row["rx_date"] or ""),
                    followup_days=r_row["followup_days"],
                    image_path=r_row["image_path"],
                    raw_text=r_row["raw_text"],
                )
                dst.add(rx)
                dst.flush()
                counts["prescriptions"] += 1

                for m_row in src.execute(
                    "SELECT * FROM medicines WHERE rx_id=?", (r_row["rx_id"],)
                ).fetchall():
                    med = Medicine(
                        prescription_id=rx.id,
                        name=m_row["name"],
                        dose=m_row["dose"] or "",
                        times_csv=m_row["times"] or "",
                        food=m_row["food"] or "",
                        duration_days=m_row["duration_days"],
                        start_date=m_row["start_date"] or rx.rx_date,
                    )
                    dst.add(med)
                    dst.flush()
                    counts["medicines"] += 1

                    for d_row in src.execute(
                        "SELECT * FROM dose_log WHERE med_id=?", (m_row["med_id"],)
                    ).fetchall():
                        d_cols = d_row.keys()
                        status_val = d_row["status"] if "status" in d_cols and d_row["status"] else (
                            "taken" if d_row["taken"] == 1 else "missed"
                        )
                        acted_at = (
                            datetime.fromisoformat(d_row["taken_at"])
                            if d_row["taken_at"]
                            else None
                        )
                        ev = DoseEvent(
                            patient_id=patient.id,
                            medicine_id=med.id,
                            scheduled_date=d_row["dose_date"],
                            scheduled_time=d_row["dose_time"],
                            scheduled_at=datetime.fromisoformat(f"{d_row['dose_date']}T{d_row['dose_time']}"),
                            status=status_val,
                            acted_at=acted_at,
                        )
                        dst.add(ev)
                        counts["dose_events"] += 1
        dst.commit()
    finally:
        src.close()
        dst.close()
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("legacy_db", help="Path to legacy SQLite DB (e.g. demo.db)")
    args = ap.parse_args()
    print("Migrated:", migrate(args.legacy_db))
