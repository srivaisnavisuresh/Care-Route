"""Generate fictional synthetic intake requests for a classroom prototype only."""
from pathlib import Path
import csv
import random

OUT = Path(__file__).parent / "data" / "synthetic_requests.csv"
random.seed(42)

EXAMPLES = {
    "routine": [
        "I would like to book a routine appointment for a recurring mild concern.",
        "Can I schedule a check-up next week? This is not urgent.",
        "I need an appointment to discuss a long-standing issue that is unchanged.",
        "Please book a regular consultation when a slot is available.",
        "I have a mild concern and would like a routine appointment.",
        "I need to renew a routine appointment and have no new symptoms.",
        "Could I get a general check-up at a convenient time?",
    ],
    "same_day_review": [
        "My symptoms are getting worse and I would like advice today.",
        "I have a new concern that I think needs a same-day appointment.",
        "The discomfort has increased since yesterday; please have staff review this today.",
        "I am worried about a new symptom and would like a clinician to review it soon.",
        "I have a persistent concern that has changed recently and need prompt advice.",
        "Please ask a member of the clinic team to review my request today.",
        "My condition feels worse than usual and I need someone to assess the request.",
    ],
    "unclear": [
        "I feel strange and do not know what appointment I need.",
        "Something is wrong but I cannot explain it clearly.",
        "I am not sure how urgent this is.",
        "I feel unwell. Please contact me to clarify.",
        "I need help but have not provided enough details.",
        "My symptoms are confusing and I am unsure what to select.",
    ],
    "emergency_indicator": [
        "I am struggling to breathe severely right now.",
        "I have severe chest pain right now.",
        "I am unconscious or cannot stay awake.",
        "There is heavy bleeding that will not stop.",
        "I suddenly cannot speak clearly and one side feels weak.",
        "I think this is a life-threatening emergency and need help now.",
    ],
}

rows = []
for label, examples in EXAMPLES.items():
    for i in range(160):
        base = random.choice(examples)
        variants = [
            base,
            base.lower(),
            base + " My preferred time is morning.",
            base + " My preferred time is afternoon.",
            "Request: " + base,
        ]
        text = random.choice(variants)
        urgency = "urgent" if label in ("same_day_review", "emergency_indicator") else (
            "unsure" if label == "unclear" else "routine"
        )
        rows.append({
            "request_id": f"SYN-{len(rows)+1:04d}",
            "description": text,
            "self_reported_urgency": urgency,
            "preferred_time": random.choice(["Morning", "Afternoon", "Evening", "Any available"]),
            "label": label,
        })

random.shuffle(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated {len(rows)} synthetic records: {OUT}")
