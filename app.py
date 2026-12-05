"""SwasthSaathi - Streamlit interface.  Run:  streamlit run app.py"""

import os
import tempfile
from datetime import timedelta

import streamlit as st

import db
import notifier
import reminders
import risk
from extractor import parse_prescription, scan_prescription

st.set_page_config(page_title="SwasthSaathi", page_icon="🩺", layout="wide")

LABELS = {
    "en": {
        "app_title": "SwasthSaathi",
        "nav_label": "Go to",
        "nav_patient": "Patient setup",
        "nav_scan": "Scan prescription",
        "nav_timeline": "Health timeline",
        "nav_today": "Today's reminders",
        "nav_refill": "Refill & follow-up",
        "nav_family": "Family view",
        "select_patient": "Patient",
        "create_patient_first": "Create a patient first in 'Patient setup'.",
        "patient_name": "Patient name",
        "age": "Age",
        "family_code": "Family code (share with relatives)",
        "timezone": "Timezone (IANA)",
        "slot_morning": "Morning slot (HH:MM)",
        "slot_afternoon": "Afternoon slot (HH:MM)",
        "slot_evening": "Evening slot (HH:MM)",
        "slot_night": "Bedtime slot (HH:MM)",
        "create": "Create",
        "patient_created": "Patient created.",
        "create_error": "Could not create patient",
        "add_family": "Add family member",
        "family_name": "Family member name",
        "relation": "Relation",
        "contact": "Phone / email",
        "added": "Added.",
        "upload_rx": "Upload prescription photo",
        "extract_mode": "Extraction method",
        "extracted_hdr": "Extracted medicines (please verify before saving)",
        "needs_check_warn": (
            "Some fields were read with low confidence or an unrecognised name. "
            "Please check the rows marked needs_check = True."
        ),
        "raw_ocr": "Raw OCR text",
        "confirm_save": "✅ Confirm and Save",
        "saved_timeline": "Saved to health timeline.",
        "no_rx": "No prescriptions recorded yet. Scan a prescription to begin.",
        "doctor_unknown": "Doctor not read",
        "export_csv": "📥 Export dose history (CSV)",
        "adherence_today": "Adherence today",
        "no_doses_today": "No medicines scheduled for today.",
        "high_risk_flag": "⚠️ Extra reminder suggested",
        "taken": "Taken",
        "skip": "Skip",
        "snooze": "Snooze 15m",
        "undo": "Undo",
        "no_alerts": "No upcoming refills or follow-ups. All good! 👍",
        "enter_code": "Enter family code",
        "send_email": "Email missed-dose and refill update to family",
        "email_none": "Nothing to report, or no family email on file.",
        "no_patient_code": "No patient found for that code.",
        "disclaimer": (
            "SwasthSaathi organises your records and reminders. "
            "It does not give medical advice. Confirm with your doctor or pharmacist."
        ),
    },
    "hi": {
        "app_title": "स्वास्थ साथी (SwasthSaathi)",
        "nav_label": "पेज चुनें",
        "nav_patient": "रोगी पंजीकरण",
        "nav_scan": "पर्चा स्कैन करें",
        "nav_timeline": "स्वास्थ्य टाइमलाइन",
        "nav_today": "आज की दवाइयाँ",
        "nav_refill": "रिफिल और फॉलो-अप",
        "nav_family": "परिवार दृश्य",
        "select_patient": "रोगी चुनें",
        "create_patient_first": "पहले 'रोगी पंजीकरण' में रोगी जोड़ें।",
        "patient_name": "रोगी का नाम",
        "age": "उम्र",
        "family_code": "परिवार कोड (रिश्तेदारों से साझा करें)",
        "timezone": "समय क्षेत्र (Timezone)",
        "slot_morning": "सुबह का समय (HH:MM)",
        "slot_afternoon": "दोपहर का समय (HH:MM)",
        "slot_evening": "शाम का समय (HH:MM)",
        "slot_night": "रात का समय (HH:MM)",
        "create": "बनाएँ",
        "patient_created": "रोगी जोड़ा गया।",
        "create_error": "रोगी नहीं बन सका",
        "add_family": "परिवार का सदस्य जोड़ें",
        "family_name": "सदस्य का नाम",
        "relation": "रिश्ता",
        "contact": "फ़ोन / ईमेल",
        "added": "सदस्य जोड़ा गया।",
        "upload_rx": "पर्चे की फोटो अपलोड करें",
        "extract_mode": "पहचानने का तरीका",
        "extracted_hdr": "पहचानी गई दवाइयाँ (सेव करने से पहले जाँच लें)",
        "needs_check_warn": (
            "कुछ दवाइयों का नाम या मात्रा स्पष्ट नहीं है। "
            "कृपया needs_check = True वाली पंक्तियाँ जाँच लें।"
        ),
        "raw_ocr": "कच्चा OCR टेक्स्ट",
        "confirm_save": "✅ पुष्टि करें और सेव करें",
        "saved_timeline": "स्वास्थ्य टाइमलाइन में सेव किया गया।",
        "no_rx": "अभी कोई पर्चा दर्ज नहीं है। शुरू करने के लिए पर्चा स्कैन करें।",
        "doctor_unknown": "डॉक्टर का नाम नहीं पढ़ा जा सका",
        "export_csv": "📥 डोज़ इतिहास निर्यात करें (CSV)",
        "adherence_today": "आज का पालन",
        "no_doses_today": "आज कोई दवाई निर्धारित नहीं है।",
        "high_risk_flag": "⚠️ अतिरिक्त रिमाइंडर सुझाया गया",
        "taken": "ले ली",
        "skip": "छोड़ें",
        "snooze": "15 मि. टालें",
        "undo": "वापस लें",
        "no_alerts": "कोई रिफिल या फॉलो-अप अलर्ट नहीं है। सब ठीक है! 👍",
        "enter_code": "परिवार कोड दर्ज करें",
        "send_email": "परिवार को छूटी हुई खुराक और रिफिल अपडेट ईमेल करें",
        "email_none": "भेजने के लिए कोई अपडेट नहीं है या परिवार का ईमेल दर्ज नहीं है।",
        "no_patient_code": "इस कोड से कोई रोगी नहीं मिला।",
        "disclaimer": (
            "स्वास्थ साथी केवल आपके रिकॉर्ड और रिमाइंडर व्यवस्थित करता है। "
            "यह चिकित्सीय सलाह नहीं देता। कृपया अपने डॉक्टर या फार्मासिस्ट से पुष्टि करें।"
        ),
    },
}

st.markdown(
    """
    <style>
    .block-container { max-width: 900px; font-size: 18px; }
    h1 { font-size: 2rem !important; }
    h2 { font-size: 1.5rem !important; }
    button[kind="secondary"], button[kind="primary"] {
        min-height: 48px !important;
        font-size: 1rem !important;
        padding: 0.5rem 1rem !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

lang_choice = st.sidebar.radio("Language / भाषा", ["English", "हिन्दी"], key="lang_toggle")
LANG = "hi" if lang_choice == "हिन्दी" else "en"


def L(key: str) -> str:
    return LABELS[LANG][key]


con = db.connect()


@st.cache_resource
def risk_model():
    return risk.train_default()


@st.cache_resource
def ner_tagger():
    import ner_tagger as nt_mod

    return nt_mod.train_default()


st.sidebar.title(L("app_title"))
nav_keys = ["nav_patient", "nav_scan", "nav_timeline", "nav_today", "nav_refill", "nav_family"]
nav_map = {L(k): k for k in nav_keys}
selected_label = st.sidebar.radio(L("nav_label"), list(nav_map.keys()))
page = nav_map[selected_label]


def pick_patient() -> int:
    rows = con.execute("SELECT * FROM patients").fetchall()
    if not rows:
        st.info(L("create_patient_first"))
        st.stop()
    label = {f"{r['name']} ({r['family_code']})": int(r["patient_id"]) for r in rows}
    return label[st.sidebar.selectbox(L("select_patient"), list(label))]


if page == "nav_patient":
    st.header(L("nav_patient"))
    with st.form("new_patient"):
        name = st.text_input(L("patient_name"))
        age = st.number_input(L("age"), 1, 120, 60)
        code = st.text_input(L("family_code"))
        tz_val = st.text_input(L("timezone"), value="Asia/Kolkata")
        c1, c2, c3, c4 = st.columns(4)
        m_slot = c1.text_input(L("slot_morning"), value="08:00")
        a_slot = c2.text_input(L("slot_afternoon"), value="14:00")
        e_slot = c3.text_input(L("slot_evening"), value="20:00")
        n_slot = c4.text_input(L("slot_night"), value="21:00")
        if st.form_submit_button(L("create")) and name and code:
            try:
                slot_cfg = {0: m_slot, 1: a_slot, 2: n_slot, "evening": e_slot}
                db.add_patient(con, name, int(age), code, timezone=tz_val, slot_times=slot_cfg)
                st.success(L("patient_created"))
            except Exception as e:
                st.error(f"{L('create_error')}: {e}")
    has_patient = con.execute("SELECT 1 FROM patients").fetchone()
    if has_patient:
        pid = pick_patient()
        with st.form("fam"):
            st.subheader(L("add_family"))
            fn = st.text_input(L("family_name"))
            rel = st.text_input(L("relation"))
            contact = st.text_input(L("contact"))
            if st.form_submit_button(L("add_family")) and fn:
                db.add_family_member(con, pid, fn, rel, contact)
                st.success(L("added"))

elif page == "nav_scan":
    pid = pick_patient()
    st.header(L("nav_scan"))
    up = st.file_uploader(L("upload_rx"), type=["png", "jpg", "jpeg"])
    if up:
        st.image(up, width=420)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        try:
            tmp.write(up.getbuffer())
            tmp.close()
            mode = st.radio(
                L("extract_mode"),
                ["Rules", "Hybrid (ML line classifier + rules)", "Trained token tagger (NER)"],
                horizontal=True,
            )
            slot_cfg = db.get_patient_slot_times(con, pid)
            line_filter = medicine_parser = None
            if mode.startswith("Hybrid"):
                from line_classifier import is_medicine_line

                line_filter = is_medicine_line
            elif mode.startswith("Trained"):
                import ner_tagger as nt

                tagger = ner_tagger()
                medicine_parser = lambda text: nt.parse_medicines(text, tagger)
            parsed = scan_prescription(tmp.name, line_filter, medicine_parser)
            if slot_cfg and not medicine_parser:
                parsed = {
                    **parsed,
                    **parse_prescription(parsed["raw_text"], line_filter, slot_times=slot_cfg),
                }
                for m in parsed["medicines"]:
                    m.setdefault("confidence", None)
                    m.setdefault("needs_check", not m["known"])
            st.subheader(L("extracted_hdr"))
            if any(m["needs_check"] for m in parsed["medicines"]):
                st.warning(L("needs_check_warn"))
            st.dataframe([{k: v for k, v in m.items() if k != "line"} for m in parsed["medicines"]])
            with st.expander(L("raw_ocr")):
                st.text(parsed["raw_text"])
            if st.button(L("confirm_save")):
                db.save_prescription(con, pid, parsed, up.name)
                st.success(L("saved_timeline"))
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)

elif page == "nav_timeline":
    pid = pick_patient()
    st.header(L("nav_timeline"))
    rx_rows = db.timeline(con, pid)
    if not rx_rows:
        st.info(L("no_rx"))
    for r in rx_rows:
        with st.expander(f"{r['rx_date']} - {r['doctor'] or L('doctor_unknown')}"):
            meds = con.execute(
                "SELECT name,dose,times,food,duration_days FROM medicines WHERE rx_id=?",
                (r["rx_id"],),
            ).fetchall()
            st.table([dict(m) for m in meds])
    st.markdown("---")
    csv_bytes = db.export_dose_log_csv(con, patient_id=pid)
    st.download_button(
        label=L("export_csv"),
        data=csv_bytes,
        file_name=f"dose_history_patient_{pid}.csv",
        mime="text/csv",
    )

elif page == "nav_today":
    pid = pick_patient()
    st.header(L("nav_today"))
    now = reminders.patient_now(con, pid)
    sched = reminders.todays_schedule(con, pid, now)
    if not sched:
        st.info(L("no_doses_today"))
    else:
        st.metric(L("adherence_today"), f"{reminders.adherence_percent(sched)}%")
        sched = risk.schedule_with_risk(con, pid, now, risk_model(), sched)
        today_iso = now.date().isoformat()
        for d in sched:
            c1, c2, c3, c4 = st.columns([4, 1, 1, 1])
            flag = f"  {L('high_risk_flag')}" if d["high_risk"] else ""
            c1.write(f"**{d['time']}**  {d['name']} {d['dose']} {d['food']}  - _{d['status']}_{flag}")
            if d["status"] in ("taken", "skipped", "snoozed"):
                if c2.button(L("undo"), key=f"un_{d['med_id']}_{d['time']}"):
                    db.undo_dose(con, d["med_id"], today_iso, d["time"])
                    st.rerun()
            else:
                if c2.button(L("taken"), key=f"tk_{d['med_id']}_{d['time']}"):
                    db.mark_taken(con, d["med_id"], today_iso, d["time"])
                    st.rerun()
                if c3.button(L("skip"), key=f"sk_{d['med_id']}_{d['time']}"):
                    db.mark_skipped(con, d["med_id"], today_iso, d["time"], reason="user_skipped")
                    st.rerun()
                if c4.button(L("snooze"), key=f"sn_{d['med_id']}_{d['time']}"):
                    until = (now + timedelta(minutes=15)).isoformat(timespec="seconds")
                    db.mark_snoozed(con, d["med_id"], today_iso, d["time"], until)
                    st.rerun()

elif page == "nav_refill":
    pid = pick_patient()
    st.header(L("nav_refill"))
    refills = reminders.refill_alerts(con, pid)
    followups = reminders.followup_due(con, pid)
    if not refills and not followups:
        st.info(L("no_alerts"))
    for a in refills:
        st.warning(f"{a['name']} runs out in {a['days_left']} day(s) (ends {a['ends_on']}).")
    for f in followups:
        st.info(f"Follow-up with {f['doctor']} due on {f['due_on']} ({f['days_left']} days).")

elif page == "nav_family":
    st.header(L("nav_family"))
    code = st.text_input(L("enter_code"))
    p = db.patient_by_code(con, code) if code else None
    if p:
        st.subheader(f"{p['name']}, {p['age']}")
        sched = reminders.todays_schedule(con, p["patient_id"])
        st.metric(L("adherence_today"), f"{reminders.adherence_percent(sched)}%")
        st.table(sched)
        if st.button(L("send_email")):
            sent = notifier.notify_family(con, p["patient_id"], dry_run=True)
            if sent:
                st.success(f"Prepared {len(sent)} email(s) (dry run, see outbox.log).")
            else:
                st.info(L("email_none"))
    elif code:
        st.error(L("no_patient_code"))

st.markdown("---")
st.caption(L("disclaimer"))
