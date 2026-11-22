"""SwasthSaathi - Streamlit interface.  Run:  streamlit run app.py"""
import os
import tempfile
from datetime import datetime

import streamlit as st

import db
import notifier
import reminders
import risk
from extractor import scan_prescription

st.set_page_config(page_title="SwasthSaathi", page_icon="🩺", layout="wide")
con = db.connect()


@st.cache_resource
def risk_model():
    return risk.train_default()


@st.cache_resource
def ner_tagger():
    import ner_tagger
    return ner_tagger.train_default()

st.sidebar.title("SwasthSaathi")
page = st.sidebar.radio("Go to", ["Patient setup", "Scan prescription", "Health timeline",
                                  "Today's reminders", "Refill & follow-up", "Family view"])


def pick_patient():
    rows = con.execute("SELECT * FROM patients").fetchall()
    if not rows:
        st.info("Create a patient first in 'Patient setup'.")
        st.stop()
    label = {f"{r['name']} ({r['family_code']})": r["patient_id"] for r in rows}
    return label[st.sidebar.selectbox("Patient", list(label))]


if page == "Patient setup":
    st.header("Patient setup")
    with st.form("new_patient"):
        name = st.text_input("Patient name")
        age = st.number_input("Age", 1, 120, 60)
        code = st.text_input("Family code (share with relatives)")
        if st.form_submit_button("Create") and name and code:
            try:
                db.add_patient(con, name, int(age), code)
                st.success("Patient created.")
            except Exception as e:
                st.error(f"Could not create patient: {e}")
    pid = pick_patient() if con.execute("SELECT 1 FROM patients").fetchone() else None
    if pid:
        with st.form("fam"):
            fn = st.text_input("Family member name")
            rel = st.text_input("Relation")
            contact = st.text_input("Phone / email")
            if st.form_submit_button("Add family member") and fn:
                db.add_family_member(con, pid, fn, rel, contact)
                st.success("Added.")

elif page == "Scan prescription":
    pid = pick_patient()
    st.header("Scan prescription")
    up = st.file_uploader("Upload prescription photo", type=["png", "jpg", "jpeg"])
    if up:
        st.image(up, width=420)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as f:
            f.write(up.getbuffer())
        mode = st.radio("Extraction method", ["Rules", "Hybrid (ML line classifier + rules)",
                                              "Trained token tagger (NER)"], horizontal=True)
        line_filter = medicine_parser = None
        if mode.startswith("Hybrid"):
            from line_classifier import is_medicine_line
            line_filter = is_medicine_line
        elif mode.startswith("Trained"):
            import ner_tagger as nt
            tagger = ner_tagger()
            medicine_parser = lambda text: nt.parse_medicines(text, tagger)
        parsed = scan_prescription(f.name, line_filter, medicine_parser)
        st.subheader("Extracted medicines (please verify)")
        if any(m["needs_check"] for m in parsed["medicines"]):
            st.warning("Some fields were read with low confidence or an unrecognised name. "
                       "Please check the rows marked needs_check = True.")
        st.dataframe([{k: v for k, v in m.items() if k != "line"} for m in parsed["medicines"]])
        with st.expander("Raw OCR text"):
            st.text(parsed["raw_text"])
        if st.button("Confirm and save"):
            db.save_prescription(con, pid, parsed, up.name)
            st.success("Saved to health timeline.")

elif page == "Health timeline":
    pid = pick_patient()
    st.header("Health timeline")
    for r in db.timeline(con, pid):
        with st.expander(f"{r['rx_date']} - {r['doctor'] or 'Doctor not read'}"):
            meds = con.execute("SELECT name,dose,times,food,duration_days FROM medicines WHERE rx_id=?",
                               (r["rx_id"],)).fetchall()
            st.table([dict(m) for m in meds])
    st.markdown("---")
    csv_bytes = db.export_dose_log_csv(con, patient_id=pid)
    st.download_button(
        label="📥 Export dose history (CSV)",
        data=csv_bytes,
        file_name=f"dose_history_patient_{pid}.csv",
        mime="text/csv",
    )

elif page == "Today's reminders":
    pid = pick_patient()
    st.header("Today's reminders")
    sched = reminders.todays_schedule(con, pid)
    st.metric("Adherence today", f"{reminders.adherence_percent(sched)}%")
    sched = risk.schedule_with_risk(con, pid, datetime.now(), risk_model(), sched)
    for d in sched:
        c1, c2 = st.columns([4, 1])
        flag = "  :warning: **high risk of missing, set an extra reminder**" if d["high_risk"] else ""
        c1.write(f"**{d['time']}**  {d['name']} {d['dose']} {d['food']}  - _{d['status']}_{flag}")
        if d["status"] != "taken" and c2.button("Taken", key=f"{d['med_id']}{d['time']}"):
            db.mark_taken(con, d["med_id"], datetime.now().date().isoformat(), d["time"])
            st.rerun()

elif page == "Refill & follow-up":
    pid = pick_patient()
    st.header("Refill and follow-up alerts")
    for a in reminders.refill_alerts(con, pid):
        st.warning(f"{a['name']} runs out in {a['days_left']} day(s) (ends {a['ends_on']}).")
    for f in reminders.followup_due(con, pid):
        st.info(f"Follow-up with {f['doctor']} due on {f['due_on']} ({f['days_left']} days).")

elif page == "Family view":
    st.header("Family view")
    code = st.text_input("Enter family code")
    p = db.patient_by_code(con, code) if code else None
    if p:
        st.subheader(f"{p['name']}, {p['age']}")
        sched = reminders.todays_schedule(con, p["patient_id"])
        st.metric("Adherence today", f"{reminders.adherence_percent(sched)}%")
        st.table(sched)
        if st.button("Email missed-dose and refill update to family"):
            sent = notifier.notify_family(con, p["patient_id"], dry_run=True)
            st.success(f"Prepared {len(sent)} email(s) (dry run, see outbox.log)." if sent
                       else "Nothing to report, or no family email on file.")
    elif code:
        st.error("No patient found for that code.")

st.markdown("---")
st.caption("SwasthSaathi organises your records and reminders. It does not give medical advice.")
