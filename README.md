
# CareRoute AI — Synthetic Clinic Intake & Routing Prototype

A classroom prototype for administrative appointment routing. It uses synthetic records only and does not diagnose or recommend treatment.

## Features
- Intake form for fictional appointment requests
- Policy-first routing rules
- Optional TF-IDF + Logistic Regression classifier
- Reasons shown for every suggestion
- Human staff review and route override
- Override reason capture and SQLite audit history
- Synthetic-data evaluation panel
- Unit tests for safety and routing behavior

## Setup (Windows PowerShell)

```powershell
cd path\to\careroute_ai
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python generate_data.py
python train_model.py
python -m unittest discover -s tests -v
streamlit run app.py
```

If PowerShell blocks activation, you can run without activating the environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe generate_data.py
.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\streamlit.exe run app.py
```

Open the local URL printed by Streamlit, normally `http://localhost:8501`.

## Safety
- Emergency keyword rules run before ML predictions.
- If emergency indicators match, the interface tells the user to contact local emergency services immediately.
- Unclear requests fall back to clarification or human review.
- Staff can override routing and record a reason.
- Do not enter real patient data.
- Synthetic test metrics are not evidence of real-world clinical performance.

## Important limitations
The phrase lists are demonstration-only and are not a clinically approved triage policy. They can miss emergencies or flag benign language. Do not use for real patient care or deploy without qualified clinical, legal, privacy, security, and accessibility review.
