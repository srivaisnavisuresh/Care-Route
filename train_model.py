"""Train a simple text classifier on synthetic administrative routing labels."""
from pathlib import Path
import json
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, accuracy_score
import joblib

BASE = Path(__file__).parent
DATA = BASE / "data" / "synthetic_requests.csv"
MODEL_DIR = BASE / "data"
MODEL_PATH = MODEL_DIR / "routing_model.joblib"
METRICS_PATH = MODEL_DIR / "model_metrics.json"

def main():
    if not DATA.exists():
        raise SystemExit("Dataset missing. Run: python generate_data.py")
    df = pd.read_csv(DATA).dropna(subset=["description", "label"])
    X_train, X_test, y_train, y_test = train_test_split(
        df["description"].astype(str), df["label"].astype(str),
        test_size=0.25, random_state=42, stratify=df["label"]
    )
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, strip_accents="unicode")),
        ("classifier", LogisticRegression(max_iter=1200, class_weight="balanced"))
    ])
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    metrics = {
        "accuracy": float(accuracy_score(y_test, pred)),
        "classification_report": classification_report(y_test, pred, output_dict=True, zero_division=0),
        "test_records": int(len(y_test)),
        "training_records": int(len(y_train)),
        "data_note": "Synthetic educational data only; metrics do not indicate clinical performance."
    }
    MODEL_DIR.mkdir(exist_ok=True)
    import joblib
    joblib.dump(model, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"Saved model: {MODEL_PATH}")
    print(f"Test accuracy on synthetic holdout: {metrics['accuracy']:.3f}")
    print("IMPORTANT: Synthetic-data metrics are not evidence of real-world clinical safety.")

if __name__ == "__main__":
    main()
