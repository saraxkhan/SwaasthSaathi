"""SQLite storage layer for SwasthSaathi."""
import sqlite3
from datetime import date, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients(
    patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, age INTEGER, family_code TEXT UNIQUE NOT NULL);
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
    UNIQUE(med_id, dose_date, dose_time));
"""


def connect(path="swasthsaathi.db"):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def add_patient(con, name, age, family_code):
    cur = con.execute("INSERT INTO patients(name, age, family_code) VALUES (?,?,?)",
                      (name, age, family_code))
    con.commit()
    return cur.lastrowid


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
        "INSERT INTO dose_log(med_id,dose_date,dose_time,taken,taken_at) VALUES (?,?,?,1,?)"
        " ON CONFLICT(med_id,dose_date,dose_time) DO UPDATE SET taken=1, taken_at=excluded.taken_at",
        (med_id, dose_date, dose_time, datetime.now().isoformat(timespec="seconds")))
    con.commit()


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
    import csv, io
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
