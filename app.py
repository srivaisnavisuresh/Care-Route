from pathlib import Path
import json
import sqlite3
import uuid
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from engine import route_request, ROUTINE, SAME_DAY, EMERGENCY, UNCLEAR
from firebase_auth import (
    firebase_sign_in, firebase_sign_up_patient, get_role_for_uid,
    get_firebase_admin, FirebaseAuthError
)

BASE = Path(__file__).parent
DATA_DIR = BASE / "data"
DB_PATH = DATA_DIR / "careroute.db"
METRICS_PATH = DATA_DIR / "model_metrics.json"
DATA_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="CareRoute AI", page_icon="🩺", layout="wide")

def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            uid TEXT NOT NULL,
            patient_email TEXT NOT NULL,
            description TEXT NOT NULL,
            urgency TEXT NOT NULL,
            preferred_time TEXT NOT NULL,
            suggested_category TEXT NOT NULL,
            final_category TEXT NOT NULL,
            source TEXT NOT NULL,
            reasons_json TEXT NOT NULL,
            warnings_json TEXT NOT NULL,
            confidence REAL,
            needs_human INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            reviewer TEXT,
            override_reason TEXT,
            reviewed_at TEXT
        )
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            action TEXT NOT NULL,
            actor TEXT NOT NULL,
            details TEXT NOT NULL
        )
        """)

def audit(request_id, action, actor, details):
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (request_id,timestamp,action,actor,details) VALUES (?,?,?,?,?)",
            (request_id, datetime.now(timezone.utc).isoformat(), action, actor, details)
        )

def add_request(uid, email, description, urgency, preferred_time):
    result = route_request(description, urgency, preferred_time)
    request_id = "CR-" + uuid.uuid4().hex[:8].upper()
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        conn.execute("""
        INSERT INTO requests
        (id,created_at,uid,patient_email,description,urgency,preferred_time,suggested_category,final_category,
         source,reasons_json,warnings_json,confidence,needs_human,status)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            request_id, now, uid, email, description, urgency, preferred_time,
            result["category"], result["category"], result["source"],
            json.dumps(result["reasons"]), json.dumps(result["warnings"]),
            result["confidence"], int(result["needs_human"]), "Pending"
        ))
    audit(request_id, "Request submitted", email, f"Suggested route: {result['category']}")
    return request_id, result

def get_requests():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM requests ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]

def get_patient_requests(uid):
    # Server-side query: patients only receive records with their own verified Firebase UID.
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM requests WHERE uid=? ORDER BY created_at DESC", (uid,)
        ).fetchall()
    return [dict(r) for r in rows]

def get_audit(request_id=None):
    with connect() as conn:
        if request_id:
            rows = conn.execute("SELECT * FROM audit_log WHERE request_id=? ORDER BY timestamp DESC", (request_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]

def update_review(request_id, final_category, reviewer, reason, status):
    with connect() as conn:
        row = conn.execute("SELECT final_category,suggested_category FROM requests WHERE id=?", (request_id,)).fetchone()
        if not row:
            return
        old_final = row["final_category"]
        override_reason = reason.strip() if final_category != row["suggested_category"] else ""
        conn.execute("""
        UPDATE requests SET final_category=?, reviewer=?, override_reason=?, status=?, reviewed_at=?
        WHERE id=?
        """, (final_category, reviewer.strip() or "Staff reviewer", override_reason, status,
              datetime.now(timezone.utc).isoformat(), request_id))
    detail = f"Previous final category: {old_final}; new category: {final_category}; status: {status}; reason: {reason.strip() or 'Not provided'}"
    audit(request_id, "Staff review/override", reviewer.strip() or "Staff reviewer", detail)

def do_login(email, password):
    auth_data = firebase_sign_in(email, password)
    # Verify the Firebase ID token server-side before trusting UID or role.
    admin_auth = get_firebase_admin()
    decoded = admin_auth.verify_id_token(auth_data["idToken"], check_revoked=True)
    uid = decoded["uid"]
    role = get_role_for_uid(uid)
    if role not in ("patient", "staff"):
        raise FirebaseAuthError("Your account has no approved CareRoute role. Contact the system administrator.")
    st.session_state["auth"] = {
        "uid": uid,
        "email": decoded.get("email", email),
        "role": role,
        "id_token": auth_data["idToken"],
    }
    st.rerun()

def do_logout():
    st.session_state.pop("auth", None)
    st.rerun()

init_db()

st.title("🩺 CareRoute AI")
st.caption("Firebase-authenticated educational prototype • Synthetic records only • Administrative routing, not diagnosis")

# Login gate. Every protected page checks the role stored server-side in Firestore.
auth = st.session_state.get("auth")
if auth:
    try:
        # Re-verify the stored token on each rerun; session state alone is not treated as identity proof.
        decoded = get_firebase_admin().verify_id_token(auth["id_token"], check_revoked=True)
        role = get_role_for_uid(decoded["uid"])
        if role != auth["role"] or decoded["uid"] != auth["uid"]:
            st.session_state.pop("auth", None)
            st.error("Your session or role is no longer valid. Please sign in again.")
            st.rerun()
        auth["email"] = decoded.get("email", auth["email"])
    except Exception:
        st.session_state.pop("auth", None)
        st.warning("Your session expired or could not be verified. Please sign in again.")
        st.rerun()

if not st.session_state.get("auth"):
    st.warning("Use synthetic data only. If this may be an emergency, contact local emergency services immediately; do not wait for this app.")
    patient_login_tab, staff_login_tab, patient_signup_tab = st.tabs(
        ["Patient login", "Staff login", "Patient registration"]
    )
    with patient_login_tab:
        st.subheader("Patient sign in")
        st.write("Access your own submitted requests.")
        with st.form("patient_login_form"):
            patient_email = st.text_input("Patient email address", key="patient_login_email")
            patient_password = st.text_input("Password", type="password", key="patient_login_password")
            patient_login = st.form_submit_button("Sign in to patient portal", type="primary", use_container_width=True)
        if patient_login:
            if not patient_email.strip() or not patient_password:
                st.error("Enter your email and password.")
            else:
                try:
                    do_login(patient_email.strip(), patient_password)
                    # do_login redirects only after verifying the account's server-side role.
                except FirebaseAuthError as e:
                    st.error(str(e))
                except Exception:
                    st.error("Sign-in could not be completed. Check Firebase setup and your credentials.")
    with staff_login_tab:
        st.subheader("Clinic staff sign in")
        st.write("For administrator-approved staff accounts only.")
        with st.form("staff_login_form"):
            staff_email = st.text_input("Staff work email", key="staff_login_email")
            staff_password = st.text_input("Password", type="password", key="staff_login_password")
            staff_login = st.form_submit_button("Sign in to staff portal", type="primary", use_container_width=True)
        if staff_login:
            if not staff_email.strip() or not staff_password:
                st.error("Enter your work email and password.")
            else:
                try:
                    # Role is checked after authentication; typing a staff email is not sufficient.
                    do_login(staff_email.strip(), staff_password)
                except FirebaseAuthError as e:
                    st.error(str(e))
                except Exception:
                    st.error("Sign-in could not be completed. Check Firebase setup and your credentials.")
        st.caption("Staff access is granted only when the verified account UID has role='staff' in Firestore. Patient accounts cannot enter the staff portal.")
    with patient_signup_tab:
        st.subheader("Create a patient account")
        st.write("Public registration can create patient accounts only. Staff accounts must be provisioned by an administrator.")
        with st.form("patient_signup_form"):
            new_email = st.text_input("Email address", key="signup_email")
            new_password = st.text_input("Password (at least 6 characters)", type="password", key="signup_password")
            confirm_password = st.text_input("Confirm password", type="password", key="signup_confirm")
            register = st.form_submit_button("Create patient account", type="primary", use_container_width=True)
        if register:
            if not new_email.strip() or not new_password:
                st.error("Enter an email and password.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                try:
                    uid = firebase_sign_up_patient(new_email.strip(), new_password)
                    st.success("Patient account created. You can now sign in.")
                    st.info("If your Firebase project requires email verification, verify your email before using the app.")
                except FirebaseAuthError as e:
                    st.error(str(e))
                except Exception:
                    st.error("Registration failed. Check Firebase setup and try again.")
    st.stop()

auth = st.session_state["auth"]
role = auth["role"]
with st.sidebar:
    st.success(f"Signed in: {role.title()}")
    st.caption(auth["email"])
    if st.button("Sign out", use_container_width=True):
        do_logout()
    st.divider()
    st.warning("Emergency? Contact local emergency services now. Do not wait for this app.")
    st.caption("Synthetic records only. Never enter real patient information.")

if role == "patient":
    st.header("Patient portal")
    st.write("Submit a fictional appointment request and view only your own requests. This prototype does not provide medical advice.")
    with st.form("patient_intake", clear_on_submit=True):
        description = st.text_area(
            "Describe your appointment request",
            placeholder="Example: I would like to schedule a routine check-up next week.",
            height=120
        )
        c1, c2 = st.columns(2)
        with c1:
            urgency = st.selectbox("How urgent do you feel this request is?", ["routine", "urgent", "unsure"], index=2)
        with c2:
            preferred_time = st.selectbox("Preferred appointment time", ["Any available", "Morning", "Afternoon", "Evening"])
        submit = st.form_submit_button("Submit request", type="primary")
    if submit:
        if not description.strip():
            st.error("Enter a fictional request description.")
        else:
            request_id, result = add_request(auth["uid"], auth["email"], description.strip(), urgency, preferred_time)
            st.success(f"Request submitted. Reference: {request_id}")
            st.markdown(f"**Suggested administrative route:** {result['category']}")
            for reason in result["reasons"]:
                st.write(f"- {reason}")
            for warning in result["warnings"]:
                if result["category"] == EMERGENCY:
                    st.error(warning)
                else:
                    st.warning(warning)
            st.info("This is not a diagnosis or clinical assessment. If you may be experiencing an emergency, contact local emergency services now.")
    st.divider()
    st.subheader("My requests")
    mine = get_patient_requests(auth["uid"])
    if mine:
        mine_df = pd.DataFrame(mine)
        st.dataframe(
            mine_df[["id", "created_at", "suggested_category", "final_category", "status", "preferred_time"]],
            use_container_width=True, hide_index=True
        )
    else:
        st.info("You have not submitted any requests yet.")

elif role == "staff":
    st.header("Clinic staff portal")
    st.caption("Only accounts with an administrator-provisioned 'staff' role can access this page.")
    page = st.radio("Staff workspace", ["Review queue", "Evaluation & safety", "Audit history"], horizontal=True)
    if page == "Review queue":
        rows = get_requests()
        if not rows:
            st.info("No requests submitted yet.")
        else:
            df = pd.DataFrame(rows)
            c1, c2, c3 = st.columns(3)
            with c1:
                status_filter = st.selectbox("Status", ["All", "Pending", "Reviewed"])
            with c2:
                category_filter = st.selectbox("Final route", ["All", ROUTINE, SAME_DAY, EMERGENCY, UNCLEAR])
            with c3:
                search = st.text_input("Search request ID or email")
            if status_filter != "All":
                df = df[df["status"] == status_filter]
            if category_filter != "All":
                df = df[df["final_category"] == category_filter]
            if search.strip():
                mask = df["id"].str.contains(search.strip(), case=False, na=False) | df["patient_email"].str.contains(search.strip(), case=False, na=False)
                df = df[mask]
            st.dataframe(
                df[["id", "created_at", "patient_email", "suggested_category", "final_category", "status", "urgency", "preferred_time"]],
                use_container_width=True, hide_index=True
            )
            if not df.empty:
                selected_id = st.selectbox("Select request to review", df["id"].tolist())
                selected = next((r for r in rows if r["id"] == selected_id), None)
                if selected:
                    st.markdown(f"### Request {selected['id']}")
                    st.write("**Patient account:**", selected["patient_email"])
                    st.write("**Original request:**", selected["description"])
                    st.write(f"**Routing source:** {selected['source']}")
                    st.write("**Explanation:**")
                    for reason in json.loads(selected["reasons_json"]):
                        st.write(f"- {reason}")
                    for warning in json.loads(selected["warnings_json"]):
                        st.warning(warning)
                    if selected["confidence"] is not None:
                        st.caption(f"Model confidence (not medical confidence): {selected['confidence']:.1%}")
                    with st.form(f"review_{selected_id}"):
                        reviewer = st.text_input("Reviewer label", value=selected.get("reviewer") or auth["email"])
                        final_category = st.selectbox(
                            "Confirm or override route", [ROUTINE, SAME_DAY, EMERGENCY, UNCLEAR],
                            index=[ROUTINE, SAME_DAY, EMERGENCY, UNCLEAR].index(selected["final_category"])
                        )
                        reason = st.text_area("Reason for override / review note")
                        status = st.selectbox("Review status", ["Reviewed", "Pending"], index=0 if selected["status"] == "Reviewed" else 1)
                        save = st.form_submit_button("Save staff decision", type="primary")
                    if save:
                        if final_category != selected["suggested_category"] and not reason.strip():
                            st.error("A reason is required when changing the suggested route.")
                        else:
                            update_review(selected_id, final_category, reviewer, reason, status)
                            st.success("Staff decision saved.")
                            st.rerun()
    elif page == "Evaluation & safety":
        st.subheader("Evaluation and safety")
        if METRICS_PATH.exists():
            metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
            c1, c2, c3 = st.columns(3)
            c1.metric("Synthetic holdout accuracy", f"{metrics.get('accuracy', 0):.1%}")
            c2.metric("Training records", metrics.get("training_records", "—"))
            c3.metric("Holdout records", metrics.get("test_records", "—"))
            report = metrics.get("classification_report", {})
            metric_rows = []
            for label, values in report.items():
                if isinstance(values, dict) and "precision" in values:
                    metric_rows.append({"Label": label, "Precision": values["precision"], "Recall": values["recall"], "F1": values["f1-score"], "Support": values["support"]})
            if metric_rows:
                st.dataframe(pd.DataFrame(metric_rows), use_container_width=True, hide_index=True)
        else:
            st.info("Run generate_data.py and train_model.py to create model metrics.")
        st.warning("Synthetic metrics do not establish real-world safety. This is not for clinical use.")
        st.write("Safety rules run before ML. Unclear cases fall back to human review. Emergency indicators display local-emergency-services guidance.")
    else:
        logs = get_audit()
        if logs:
            st.dataframe(pd.DataFrame(logs)[["timestamp", "request_id", "action", "actor", "details"]], use_container_width=True, hide_index=True)
        else:
            st.info("No audit events yet.")
