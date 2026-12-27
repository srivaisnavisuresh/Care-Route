# CareRoute AI — Firebase role-separated prototype

## What changed
- Separate Patient portal and Clinic Staff portal selection at sign-in.
- Patient self-registration only; the server assigns role `patient`.
- Staff accounts must be created by an administrator and assigned `role: "staff"` in Firestore.
- Firebase Authentication validates email/password; the backend verifies the Firebase ID token.
- Every rerun checks the ID token and looks up the role from Firestore.
- Patient portal queries only records belonging to the authenticated Firebase UID.
- Staff portal is rendered only when the verified role is `staff`.
- Staff overrides require a reason and are written to the audit log.

## 1. Create Firebase project
1. Open https://console.firebase.google.com/ and create a project.
2. In Project settings > General > Your apps, register a Web app and copy its Web API key.
3. Go to Authentication > Sign-in method and enable Email/Password.
4. Go to Firestore Database and create a database.
5. In Project settings > Service accounts, generate a private key for a service account. Store it securely; never commit it or share it publicly.

## 2. Configure local secrets
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`.

Fill in:
- `FIREBASE_API_KEY`: Web API key from Firebase project settings.
- `FIREBASE_SERVICE_ACCOUNT_JSON`: full service-account JSON as a single-line JSON string, OR use `FIREBASE_SERVICE_ACCOUNT_PATH` with a local path.

For easiest local setup, the service-account JSON can be stored as a one-line escaped JSON string. Do not upload secrets.toml to GitHub. Add it to `.gitignore`.

Example `.gitignore`:
```
.streamlit/secrets.toml
*.json
.venv/
__pycache__/
data/*.db
data/*.joblib
```
Do not ignore all JSON if you want to keep the generated model metrics; adjust `.gitignore` as needed.

## 3. Apply Firestore security rules
In Firebase Console > Firestore Database > Rules, paste the contents of `firestore.rules` and publish.

The application uses the Firebase Admin SDK on the server, so Admin SDK operations bypass Firestore security rules. Keep the service account secret and restrict access to the machine running Streamlit.

## 4. Create the first staff account
1. Start the app and use Patient registration to create an account with the staff member's work email.
2. In Firebase Console > Authentication > Users, find that account and copy its UID.
3. In Firestore, create collection `users`, then a document whose document ID is exactly that UID.
4. Add fields:
   - `role` (string): `staff`
   - `email` (string): staff member's email in lowercase
   - `role_assigned_by` (string): `administrator`
5. Sign out and sign back in. The verified Firestore role determines access.

Patient self-registration always writes `role: patient`; the user cannot choose staff in the registration form. Do not grant staff role to ordinary users.

## 5. Install and run (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe generate_data.py
.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m streamlit run app.py
```
Open the URL Streamlit prints, usually http://localhost:8501.

## Important security notes
- Never place service-account credentials in frontend code, GitHub, screenshots, or shared ZIPs.
- The Streamlit backend and its SQLite database must run on a trusted server. SQLite is local to that server; it is not shared across multiple app instances.
- This prototype does not yet implement password reset, email verification enforcement, rate limiting, production-grade session revocation, encrypted database storage, or a production audit retention policy.
- A production deployment should use managed secret storage, HTTPS, least-privilege service accounts, robust server-side authorization, and a proper shared database with access controls.
- Do not use real patient data. This is not clinically validated and must not be used for real patient care.
