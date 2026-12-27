"""Firebase Authentication REST API + Firebase Admin/Firestore role lookup.

Public signup always assigns 'patient'. Never accept a role from the signup form.
Staff role documents must be created by an administrator in Firestore.
"""
import os
import requests
import streamlit as st
import firebase_admin
from firebase_admin import credentials, auth, firestore

class FirebaseAuthError(Exception):
    pass

def _secret(name, default=None):
    try:
        val = st.secrets.get(name, default)
        if val:
            return val
    except Exception:
        pass
    return os.environ.get(name, default)

def _api_key():
    key = _secret("FIREBASE_API_KEY")
    if not key:
        raise FirebaseAuthError("Firebase API key is missing. Configure it in .streamlit/secrets.toml.")
    return key

def firebase_sign_in(email, password):
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={_api_key()}"
    try:
        response = requests.post(url, json={
            "email": email, "password": password, "returnSecureToken": True
        }, timeout=15)
    except requests.RequestException:
        raise FirebaseAuthError("Could not reach Firebase Authentication. Check your internet connection.")
    data = response.json()
    if response.ok and "idToken" in data:
        return data
    code = data.get("error", {}).get("message", "AUTHENTICATION_FAILED")
    messages = {
        "EMAIL_NOT_FOUND": "No account exists for that email.",
        "INVALID_PASSWORD": "Email or password is incorrect.",
        "INVALID_LOGIN_CREDENTIALS": "Email or password is incorrect.",
        "USER_DISABLED": "This account has been disabled.",
        "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many attempts. Try again later.",
        "INVALID_EMAIL": "Enter a valid email address.",
    }
    raise FirebaseAuthError(messages.get(code, f"Firebase sign-in failed: {code}"))

def firebase_sign_up_patient(email, password):
    if len(password) < 6:
        raise FirebaseAuthError("Password must contain at least 6 characters.")
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={_api_key()}"
    try:
        response = requests.post(url, json={
            "email": email, "password": password, "returnSecureToken": True
        }, timeout=15)
    except requests.RequestException:
        raise FirebaseAuthError("Could not reach Firebase Authentication. Check your internet connection.")
    data = response.json()
    if not response.ok or "localId" not in data:
        code = data.get("error", {}).get("message", "SIGNUP_FAILED")
        messages = {
            "EMAIL_EXISTS": "An account with this email already exists.",
            "INVALID_EMAIL": "Enter a valid email address.",
            "WEAK_PASSWORD : Password should be at least 6 characters": "Choose a stronger password.",
        }
        raise FirebaseAuthError(messages.get(code, f"Firebase registration failed: {code}"))
    uid = data["localId"]
    # Admin SDK writes the role; users cannot self-select 'staff' in the form.
    get_firestore().collection("users").document(uid).set({
        "role": "patient",
        "email": email.lower().strip(),
        "created_at": firestore.SERVER_TIMESTAMP,
        "role_assigned_by": "self-registration"
    })
    return uid

def get_firebase_admin():
    if not firebase_admin._apps:
        service_account_json = _secret("FIREBASE_SERVICE_ACCOUNT_JSON")
        service_account_path = _secret("FIREBASE_SERVICE_ACCOUNT_PATH")
        if service_account_json:
            import json
            try:
                cred_info = json.loads(service_account_json)
                cred = credentials.Certificate(cred_info)
            except Exception as exc:
                raise FirebaseAuthError("FIREBASE_SERVICE_ACCOUNT_JSON is not valid service-account JSON.") from exc
        elif service_account_path:
            cred = credentials.Certificate(service_account_path)
        else:
            raise FirebaseAuthError(
                "Firebase Admin credentials are missing. Configure FIREBASE_SERVICE_ACCOUNT_JSON "
                "or FIREBASE_SERVICE_ACCOUNT_PATH in secrets."
            )
        firebase_admin.initialize_app(cred)
    return auth

def get_firestore():
    get_firebase_admin()
    return firestore.client()

def get_role_for_uid(uid):
    doc = get_firestore().collection("users").document(uid).get()
    if not doc.exists:
        return None
    role = doc.to_dict().get("role")
    return role if role in ("patient", "staff") else None
