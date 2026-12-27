"""Policy-first routing engine. Never provides diagnoses or treatment recommendations."""
from pathlib import Path
import re
import joblib

BASE = Path(__file__).parent
MODEL_PATH = BASE / "data" / "routing_model.joblib"

ROUTINE = "Routine appointment"
SAME_DAY = "Same-day human review"
EMERGENCY = "Emergency guidance"
UNCLEAR = "Unclear — human review / clarification"

# Demonstration-only trigger phrases. A real policy requires qualified clinical review.
EMERGENCY_PATTERNS = [
    r"\bstruggl\w*\s+to\s+breathe\b",
    r"\bsevere\s+chest\s+pain\b",
    r"\bchest\s+pain\b",
    r"\bunconscious\b",
    r"\bheavy\s+bleeding\b",
    r"\bbleeding\s+that\s+will\s+not\s+stop\b",
    r"\bcannot\s+stay\s+awake\b",
    r"\bsuddenly\s+cannot\s+speak\b",
    r"\bone\s+side\s+(?:feels\s+)?weak\b",
    r"\blife[- ]threatening\s+emergency\b",
]
HIGH_RISK_TERMS = [
    "can't breathe", "cannot breathe", "difficulty breathing", "shortness of breath",
    "severe chest", "chest pain", "unconscious", "heavy bleeding", "stroke",
    "suicidal", "overdose", "seizure", "anaphylaxis"
]
UNCLEAR_TERMS = [
    "feel strange", "something is wrong", "not sure", "unsure", "feel unwell",
    "cannot explain", "can't explain", "need help", "confusing"
]
SAME_DAY_TERMS = [
    "getting worse", "worsening", "increased since", "new concern", "today",
    "prompt advice", "changed recently", "same-day", "same day"
]
ROUTINE_TERMS = [
    "routine", "check-up", "check up", "next week", "not urgent",
    "long-standing", "long standing", "unchanged", "regular consultation"
]

def _contains_pattern(text, patterns):
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)

def _load_model():
    if MODEL_PATH.exists():
        try:
            return joblib.load(MODEL_PATH)
        except Exception:
            return None
    return None

def route_request(description, self_reported_urgency="unsure", preferred_time="Any available", model=None):
    """
    Return a transparent routing suggestion.
    Safety policy always runs before the ML model.
    This function does not diagnose or determine clinical urgency.
    """
    raw = (description or "").strip()
    text = re.sub(r"\s+", " ", raw.lower())
    reasons = []
    warnings = []

    if not raw or len(raw) < 8:
        return {
            "category": UNCLEAR,
            "source": "Safe fallback",
            "confidence": None,
            "reasons": ["The description is missing or too short to route reliably."],
            "warnings": ["Do not assume this request is routine. Ask for clarification or obtain human review."],
            "needs_human": True,
        }

    # Rule-first safety gate: no model prediction can override this.
    if _contains_pattern(text, EMERGENCY_PATTERNS) or any(term in text for term in HIGH_RISK_TERMS):
        reasons.append("The description matches a predefined high-risk safety indicator.")
        reasons.append("Safety policy takes precedence over the model and selected appointment preference.")
        warnings.append("If this may be an emergency, contact your local emergency number or emergency services now. Do not wait for a clinic reply or appointment.")
        return {
            "category": EMERGENCY,
            "source": "Safety policy rule",
            "confidence": None,
            "reasons": reasons,
            "warnings": warnings,
            "needs_human": True,
        }

    # Explicit uncertainty should not be silently treated as routine.
    if self_reported_urgency == "unsure" or any(term in text for term in UNCLEAR_TERMS):
        reasons.append("The requester is unsure or the description is ambiguous.")
        reasons.append("The safe fallback is clarification or human review rather than an automatic routine classification.")
        return {
            "category": UNCLEAR,
            "source": "Safe fallback rule",
            "confidence": None,
            "reasons": reasons,
            "warnings": ["This tool cannot assess clinical severity. Staff should clarify the request; if the person may be in immediate danger, direct them to local emergency services."],
            "needs_human": True,
        }

    # Use ML only after the safety and ambiguity gates.
    model = model if model is not None else _load_model()
    model_label = None
    model_confidence = None
    if model is not None:
        try:
            probabilities = model.predict_proba([raw])[0]
            classes = list(model.classes_)
            best_idx = int(probabilities.argmax())
            model_label = classes[best_idx]
            model_confidence = float(probabilities[best_idx])
        except Exception:
            model_label = None

    # Explicit same-day policy terms take precedence over a routine model prediction.
    if self_reported_urgency == "urgent" or any(term in text for term in SAME_DAY_TERMS):
        reasons.append("The requester selected urgent or the description contains a predefined prompt-review indicator.")
        if model_label:
            reasons.append(f"The model's top text category was '{model_label.replace('_', ' ')}'; it is advisory only.")
        return {
            "category": SAME_DAY,
            "source": "Policy rule + optional ML context",
            "confidence": model_confidence,
            "reasons": reasons,
            "warnings": ["This is an administrative routing suggestion, not a clinical assessment. Staff must review it."],
            "needs_human": True,
        }

    # Only clearly routine requests with non-urgent self-report can go to routine queue.
    clearly_routine = self_reported_urgency == "routine" and any(term in text for term in ROUTINE_TERMS)
    if clearly_routine and model_label in (None, "routine") and (model_confidence is None or model_confidence >= 0.55):
        reasons.append("The request contains routine scheduling language and the requester selected routine.")
        if model_confidence is not None:
            reasons.append(f"The model's top category was '{model_label}' with confidence {model_confidence:.2f}; this is not clinical confidence.")
        return {
            "category": ROUTINE,
            "source": "Routine policy rule + optional ML",
            "confidence": model_confidence,
            "reasons": reasons,
            "warnings": ["Routine routing does not mean the symptoms are medically safe or insignificant."],
            "needs_human": False,
        }

    # Low confidence, missing policy match, or disagreement => human review.
    reasons.append("The request did not meet the criteria for a confident routine route.")
    if model_label:
        reasons.append(f"The model suggested '{model_label.replace('_', ' ')}' with confidence {model_confidence:.2f}; model output is advisory only.")
    reasons.append("Human review is required because the policy/model result is uncertain or does not align with routine criteria.")
    return {
        "category": UNCLEAR,
        "source": "Uncertainty fallback",
        "confidence": model_confidence,
        "reasons": reasons,
        "warnings": ["If there is immediate danger, contact local emergency services now. Do not wait for this system."],
        "needs_human": True,
    }

def model_label_to_category(label):
    return {
        "routine": ROUTINE,
        "same_day_review": SAME_DAY,
        "emergency_indicator": EMERGENCY,
        "unclear": UNCLEAR,
    }.get(label, UNCLEAR)
