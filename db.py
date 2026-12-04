"""SQLite storage layer for SwasthSaathi."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

DEFAULT_TZ = "Asia/Kolkata"

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients(
    patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    age INTEGER,
    family_code TEXT UNIQUE NOT NULL,
    timezone TEXT DEFAULT 'Asia/Kolkata',
    slot_times_json TEXT);
CREATE TABLE IF NOT EXISTS family_members(
    member_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(patient_id),
    name TEXT NOT NULL, relation TEXT, contact TEXT);
CREATE TABLE IF NOT EXISTS prescriptions(
    rx_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(patient_id),
    doctor TEXT, rx_date TEXT, followup_days INTEGER,
    image_path TEXT, raw_text TEXT);
CREATE TABLE IF NOT EXISTS medicines(
    med_id INTEGER PRIMARY KEY AUTOINCREMENT,
    rx_id INTEGER NOT NULL REFERENCES prescriptions(rx_id),
    name TEXT NOT NULL, dose TEXT, times TEXT, food TEXT,
    duration_days INTEGER, start_date TEXT);
CREATE TABLE IF NOT EXISTS dose_log(
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    med_id INTEGER NOT NULL REFERENCES medicines(med_id),
    dose_date TEXT NOT NULL, dose_time TEXT NOT NULL,
    taken INTEGER DEFAULT 0, taken_at TEXT,
    status TEXT DEFAULT 'taken', skip_reason TEXT, snoozed_until TEXT,
    UNIQUE(med_id, dose_date, dose_time));
"""


def _ensure_migrations(con: sqlite3.Connection) -> None:
    """Apply additive schema migrations for existing SQLite databases."""
    pcols = {r["name"] for r in con.execute("PRAGMA table_info(patients)").fetchall()}
    if "timezone" not in pcols:
        con.execute("ALTER TABLE patients ADD COLUMN timezone TEXT DEFAULT 'Asia/Kolkata'")
    if "slot_times_json" not in pcols:
        con.execute("ALTER TABLE patients ADD COLUMN slot_times_json TEXT")

    dcols = {r["name"] for r in con.execute("PRAGMA table_info(dose_log)").fetchall()}
    if "status" not in dcols:
        con.execute("ALTER TABLE dose_log ADD COLUMN status TEXT DEFAULT 'taken'")
    if "skip_reason" not in dcols:
        con.execute("ALTER TABLE dose_log ADD COLUMN skip_reason TEXT")
    if "snoozed_until" not in dcols:
        con.execute("ALTER TABLE dose_log ADD COLUMN snoozed_until TEXT")
    con.commit()


def connect(path=None):
    db_path = path or os.environ.get("SS_DB") or "swasthsaathi.db"
    con = sqlite3.connect(db_path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _ensure_migrations(con)
    return con


@contextmanager
def open_db(path=None):
    """Context-managed SQLite session."""
    con = connect(path)
    try:
        yield con
    finally:
        con.close()


def add_patient(con, name, age, family_code, timezone=DEFAULT_TZ, slot_times=None):
    slot_json = json.dumps({str(k): v for k, v in slot_times.items()}) if slot_times else None
    cur = con.execute(
        "INSERT INTO patients(name, age, family_code, timezone, slot_times_json) VALUES (?,?,?,?,?)",
        (name, age, family_code, timezone or DEFAULT_TZ, slot_json),
    )
    con.commit()
    return cur.lastrowid


def get_patient(con, patient_id):
    return con.execute("SELECT * FROM patients WHERE patient_id=?", (patient_id,)).fetchone()


def get_patient_slot_times(con, patient_id):
    row = get_patient(con, patient_id)
    if not row or not row["slot_times_json"]:
        return None
    raw = json.loads(row["slot_times_json"])
    return {(int(k) if k.isdigit() else k): v for k, v in raw.items()}


def update_patient_settings(con, patient_id, timezone=None, slot_times=None):
    if timezone is not None:
        con.execute("UPDATE patients SET timezone=? WHERE patient_id=?", (timezone, patient_id))
    if slot_times is not None:
        slot_json = json.dumps({str(k): v for k, v in slot_times.items()})
        con.execute("UPDATE patients SET slot_times_json=? WHERE patient_id=?", (slot_json, patient_id))
    con.commit()


def add_family_member(con, patient_id, name, relation, contact=""):
    con.execute("INSERT INTO family_members(patient_id,name,relation,contact) VALUES (?,?,?,?)",
                (patient_id, name, relation, contact))
    con.commit()


def save_prescription(con, patient_id, parsed, image_path="", start=None):
    start = start or date.today().isoformat()
    cur = con.execute(
        "INSERT INTO prescriptions(patient_id,doctor,rx_date,followup_days,image_path,raw_text)"
        " VALUES (?,?,?,?,?,?)",
        (patient_id, parsed.get("doctor"), parsed.get("date") or start,
         parsed.get("followup_days"), image_path, parsed.get("raw_text", "")))
    rx_id = cur.lastrowid
    for m in parsed["medicines"]:
        con.execute(
            "INSERT INTO medicines(rx_id,name,dose,times,food,duration_days,start_date)"
            " VALUES (?,?,?,?,?,?,?)",
            (rx_id, m["name"], m["dose"], ",".join(m["times"]), m["food"],
             m["duration_days"], start))
    con.commit()
    return rx_id


def patient_by_code(con, code):
    return con.execute("SELECT * FROM patients WHERE family_code=?", (code,)).fetchone()


def timeline(con, patient_id):
    return con.execute(
        "SELECT * FROM prescriptions WHERE patient_id=? ORDER BY rx_id DESC",
        (patient_id,)).fetchall()


def medicines_for_patient(con, patient_id):
    return con.execute(
        "SELECT m.* FROM medicines m JOIN prescriptions r ON m.rx_id=r.rx_id"
        " WHERE r.patient_id=?", (patient_id,)).fetchall()


def mark_taken(con, med_id, dose_date, dose_time):
    con.execute(
        "INSERT INTO dose_log(med_id,dose_date,dose_time,taken,taken_at,status,skip_reason,snoozed_until)"
        " VALUES (?,?,?,1,?,'taken',NULL,NULL)"
        " ON CONFLICT(med_id,dose_date,dose_time) DO UPDATE SET"
        " taken=1, taken_at=excluded.taken_at, status='taken', skip_reason=NULL, snoozed_until=NULL",
        (med_id, dose_date, dose_time, datetime.now().isoformat(timespec="seconds")))
    con.commit()


def mark_skipped(con, med_id, dose_date, dose_time, reason=""):
    con.execute(
        "INSERT INTO dose_log(med_id,dose_date,dose_time,taken,taken_at,status,skip_reason,snoozed_until)"
        " VALUES (?,?,?,0,?,'skipped',?,NULL)"
        " ON CONFLICT(med_id,dose_date,dose_time) DO UPDATE SET"
        " taken=0, taken_at=excluded.taken_at, status='skipped', skip_reason=excluded.skip_reason, snoozed_until=NULL",
        (med_id, dose_date, dose_time, datetime.now().isoformat(timespec="seconds"), reason))
    con.commit()


def mark_snoozed(con, med_id, dose_date, dose_time, snoozed_until):
    con.execute(
        "INSERT INTO dose_log(med_id,dose_date,dose_time,taken,taken_at,status,skip_reason,snoozed_until)"
        " VALUES (?,?,?,0,?,'snoozed',NULL,?)"
        " ON CONFLICT(med_id,dose_date,dose_time) DO UPDATE SET"
        " taken=0, taken_at=excluded.taken_at, status='snoozed', skip_reason=NULL, snoozed_until=excluded.snoozed_until",
        (med_id, dose_date, dose_time, datetime.now().isoformat(timespec="seconds"), snoozed_until))
    con.commit()


def undo_dose(con, med_id, dose_date, dose_time):
    """Revert a taken/skipped/snoozed action for a scheduled dose slot."""
    con.execute(
        "DELETE FROM dose_log WHERE med_id=? AND dose_date=? AND dose_time=?",
        (med_id, dose_date, dose_time),
    )
    con.commit()


def dose_statuses(con, patient_id, day):
    """Return {(med_id, dose_time): {'status': ..., 'skip_reason': ..., 'snoozed_until': ...}}."""
    rows = con.execute(
        "SELECT l.med_id, l.dose_time, l.taken, l.status, l.skip_reason, l.snoozed_until"
        " FROM dose_log l JOIN medicines m ON l.med_id=m.med_id"
        " JOIN prescriptions r ON m.rx_id=r.rx_id"
        " WHERE r.patient_id=? AND l.dose_date=?",
        (patient_id, day),
    ).fetchall()
    out = {}
    for r in rows:
        st = r["status"] or ("taken" if r["taken"] == 1 else "missed")
        if r["taken"] == 1 and st not in ("taken",):
            st = "taken"
        out[(r["med_id"], r["dose_time"])] = {
            "status": st,
            "skip_reason": r["skip_reason"] or "",
            "snoozed_until": r["snoozed_until"] or "",
        }
    return out


def materialize_missed(con, patient_id, target_date=None):
    """Persist explicit 'missed' rows for past unlogged slots on target_date (default yesterday)."""
    d = target_date or (date.today() - timedelta(days=1))
    day_iso = d.isoformat()
    existing = dose_statuses(con, patient_id, day_iso)
    count = 0
    for m in medicines_for_patient(con, patient_id):
        if not m["times"]:
            continue
        start = date.fromisoformat(m["start_date"])
        end = start + timedelta(days=m["duration_days"] or 3650)
        if not (start <= d < end):
            continue
        for t in m["times"].split(","):
            if (m["med_id"], t) not in existing:
                con.execute(
                    "INSERT OR IGNORE INTO dose_log(med_id,dose_date,dose_time,taken,taken_at,status)"
                    " VALUES (?,?,?,0,?,'missed')",
                    (m["med_id"], day_iso, t, datetime.now().isoformat(timespec="seconds")),
                )
                count += 1
    con.commit()
    return count


def taken_set(con, patient_id, day):
    rows = con.execute(
        "SELECT l.med_id, l.dose_time FROM dose_log l JOIN medicines m ON l.med_id=m.med_id"
        " JOIN prescriptions r ON m.rx_id=r.rx_id"
        " WHERE r.patient_id=? AND l.dose_date=? AND l.taken=1", (patient_id, day)).fetchall()
    return {(r["med_id"], r["dose_time"]) for r in rows}


def taken_all(con, patient_id):
    """Every confirmed dose of a patient as a set of (med_id, dose_date, dose_time)."""
    rows = con.execute(
        "SELECT l.med_id, l.dose_date, l.dose_time FROM dose_log l JOIN medicines m ON l.med_id=m.med_id"
        " JOIN prescriptions r ON m.rx_id=r.rx_id WHERE r.patient_id=? AND l.taken=1", (patient_id,)).fetchall()
    return {(r["med_id"], r["dose_date"], r["dose_time"]) for r in rows}


def export_dose_log_csv(con, path=None, patient_id=None) -> str:
    """Export dose_log history joined with medicines and patient info to CSV format.

    If path is given, writes to that file path.
    Returns the CSV content as a string.
    """
    import csv
    import io
    query = """
    SELECT
        p.patient_id, p.name AS patient_name, p.age, p.family_code,
        r.rx_id, r.doctor, r.rx_date,
        m.med_id, m.name AS medicine_name, m.dose, m.times, m.food,
        m.duration_days, m.start_date,
        l.log_id, l.dose_date, l.dose_time, l.taken, l.taken_at
    FROM dose_log l
    JOIN medicines m ON l.med_id = m.med_id
    JOIN prescriptions r ON m.rx_id = r.rx_id
    JOIN patients p ON r.patient_id = p.patient_id
    """
    params = ()
    if patient_id is not None:
        query += " WHERE p.patient_id = ?"
        params = (patient_id,)
    query += " ORDER BY l.dose_date DESC, l.dose_time DESC, l.log_id DESC"

    rows = con.execute(query, params).fetchall()

    fieldnames = [
        "patient_id", "patient_name", "age", "family_code",
        "rx_id", "doctor", "rx_date",
        "med_id", "medicine_name", "dose", "times", "food",
        "duration_days", "start_date",
        "log_id", "dose_date", "dose_time", "taken", "taken_at"
    ]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r[k] for k in fieldnames})

    content = out.getvalue()
    if path:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(content)
    return content
