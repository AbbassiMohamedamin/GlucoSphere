"""The in-app assistant.

Retrieval over the Neo4j knowledge graph with templated responses - **not an
LLM**. That is a deliberate choice for a health product: every sentence it
returns is traceable to a seeded, reviewed node, so it cannot invent a drug
interaction or a threshold. The cost is that it only answers what the graph
covers, which is why unmatched questions say so plainly instead of guessing.

Swapping in a model later means replacing :func:`answer` and keeping the same
retrieval as grounding.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.graph.driver import graph
from app.graph.repositories import personalization
from app.models import PatientProfile
from app.services import questions as question_service

DISCLAIMER = (
    "This is general information and a screening aid, not medical advice. "
    "Talk to your own clinician about decisions on your care."
)

#: Keyword -> graph intent. Ordered: the first match wins, so put specific
#: topics before general ones.
_INTENTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("retinopathy", "eye", "eyes", "vision", "sight", "blurred"), "retinopathy"),
    (("hba1c", "a1c", "glycated", "glycohaemoglobin"), "hba1c"),
    (("fibre", "fiber", "carb", "carbs", "sugar", "diet", "eat", "food",
      "breakfast", "meal"), "diet"),
    (("exercise", "activity", "walk", "walking", "gym", "active", "sport"),
     "activity"),
    (("sleep", "tired", "insomnia", "apnoea", "apnea"), "sleep"),
    (("smoke", "smoking", "cigarette", "vape"), "smoking"),
    (("blood pressure", "hypertension", "bp", "systolic", "diastolic"),
     "blood_pressure"),
    (("weight", "bmi", "obese", "obesity", "waist"), "weight"),
    (("kidney", "nephropathy", "creatinine"), "kidney"),
    (("nerve", "neuropathy", "numb", "tingling", "feet", "foot"), "neuropathy"),
    (("medication", "metformin", "insulin", "tablets", "drug", "treatment"),
     "medication"),
    (("risk", "score", "my risk", "likelihood"), "risk"),
)

_INTENT_TO_FACTOR: dict[str, str] = {
    "diet": "high_sugar_diet",
    "activity": "physical_inactivity",
    "sleep": "poor_sleep",
    "smoking": "smoking",
    "blood_pressure": "hypertension",
    "weight": "obesity",
    "hba1c": "hyperglycaemia",
}

FACTOR_CONTEXT = """
MATCH (rf:RiskFactor {code: $code})
OPTIONAL MATCH (rf)-[m:MITIGATED_BY]->(i:Intervention)
RETURN rf.name AS name, rf.description AS description,
       rf.modifiable AS modifiable,
       [x IN collect(DISTINCT {
          name: i.name, description: i.description,
          category: i.category, effort: i.effort,
          effect: m.expected_effect, evidence: m.evidence_level
       }) WHERE x.name IS NOT NULL] AS interventions
"""

COMPLICATION_CONTEXT = """
MATCH (c:Complication)
WHERE c.code IN $codes
OPTIONAL MATCH (cond:Condition)-[l:LEADS_TO]->(c)
RETURN c.code AS code, c.name AS name, c.stage AS stage,
       c.description AS description,
       max(l.typical_onset_years) AS typical_onset_years
ORDER BY c.stage
"""

MEDICATION_CONTEXT = """
MATCH (c:Condition {code: 'type_2_diabetes'})-[:TREATED_BY]->(m:Medication)
RETURN m.name AS name, m.drug_class AS drug_class
ORDER BY m.name
"""


def classify(question: str) -> str:
    lowered = question.lower()
    for keywords, intent in _INTENTS:
        if any(keyword in lowered for keyword in keywords):
            return intent
    return "unknown"


def _factor_answer(intent: str) -> dict[str, Any] | None:
    code = _INTENT_TO_FACTOR.get(intent)
    if code is None:
        return None
    rows = graph.read(FACTOR_CONTEXT, code=code)
    if not rows:
        return None
    row = rows[0]
    actions = sorted(
        row.get("interventions") or [],
        key=lambda item: (item.get("effect") or 0),
        reverse=True,
    )[:3]
    lines = [row.get("description") or row["name"]]
    if actions:
        lines.append("Things that help:")
        lines.extend(f"- {a['name']}. {a.get('description') or ''}".strip()
                     for a in actions)
    return {
        "intent": intent,
        "text": "\n".join(lines),
        "sources": [{"type": "RiskFactor", "name": row["name"]}]
        + [{"type": "Intervention", "name": a["name"]} for a in actions],
    }


def _retinopathy_answer() -> dict[str, Any]:
    stages = graph.read(
        COMPLICATION_CONTEXT,
        codes=["No_DR", "Mild", "Moderate", "Severe", "Proliferate_DR"],
    )
    lines = [
        "Diabetic retinopathy is damage to the blood vessels at the back of the "
        "eye. It is graded in five stages:",
    ]
    lines.extend(
        f"- {row['name']}: {row['description']}"
        for row in stages if row.get("description")
    )
    lines.append(
        "It usually causes no symptoms until it is advanced, which is why "
        "screening matters. You can upload a retinal photograph here for a "
        "screening check."
    )
    return {
        "intent": "retinopathy",
        "text": "\n".join(lines),
        "sources": [{"type": "Complication", "name": row["name"]} for row in stages],
    }


def _medication_answer() -> dict[str, Any]:
    rows = graph.read(MEDICATION_CONTEXT)
    lines = [
        "These are the main classes of medicine used for type 2 diabetes. "
        "Which one suits someone depends on their situation, so this is "
        "background rather than a recommendation:",
    ]
    lines.extend(f"- {row['name']} ({row['drug_class']})" for row in rows)
    return {
        "intent": "medication",
        "text": "\n".join(lines),
        "sources": [{"type": "Medication", "name": row["name"]} for row in rows],
    }


def _risk_answer(db: Session, profile: PatientProfile) -> dict[str, Any]:
    from app.services import risk as risk_service

    values = risk_service.collect_values(db, profile)
    completeness = question_service.completeness(db, profile)
    factors = personalization.factors(str(profile.id))
    modifiable = [f["name"] for f in factors if f.get("modifiable")]

    lines = [
        f"Your profile is {completeness['label']} complete "
        f"({completeness['weighted'] * 100:.0f}% by weight).",
    ]
    if modifiable:
        lines.append(
            "The things in your profile that you could act on are: "
            + ", ".join(modifiable[:5]) + "."
        )
    fixed = [f["name"] for f in factors if not f.get("modifiable")]
    if fixed:
        lines.append(
            "These raise your risk but cannot be changed: " + ", ".join(fixed) + "."
        )
    if values.get("hba1c") is None:
        lines.append(
            "Adding an HbA1c result would unlock the clinically verified score."
        )
    return {
        "intent": "risk",
        "text": "\n".join(lines),
        "sources": [{"type": "RiskFactor", "name": f["name"]} for f in factors],
    }


def answer(db: Session, profile: PatientProfile, question: str) -> dict[str, Any]:
    intent = classify(question)

    response: dict[str, Any] | None = None
    if intent == "retinopathy":
        response = _retinopathy_answer()
    elif intent == "medication":
        response = _medication_answer()
    elif intent == "risk":
        response = _risk_answer(db, profile)
    elif intent in ("kidney", "neuropathy"):
        rows = graph.read(
            COMPLICATION_CONTEXT,
            codes=["nephropathy" if intent == "kidney" else "neuropathy"],
        )
        if rows:
            response = {
                "intent": intent,
                "text": rows[0]["description"],
                "sources": [{"type": "Complication", "name": rows[0]["name"]}],
            }
    else:
        response = _factor_answer(intent)

    if response is None:
        response = {
            "intent": "unknown",
            "text": (
                "I can only answer from this platform's reviewed health "
                "information, and I do not have anything on that. I can help "
                "with diet, activity, sleep, smoking, weight, blood pressure, "
                "HbA1c, retinopathy and what is driving your own risk score."
            ),
            "sources": [],
        }

    response["disclaimer"] = DISCLAIMER
    return response


def suggested_prompts(db: Session, profile: PatientProfile) -> list[str]:
    """Prompts grounded in this patient's own graph factors."""
    factors = personalization.factors(str(profile.id))
    prompts = [f"What can I do about {f['name'].lower()}?"
               for f in factors if f.get("modifiable")][:2]
    prompts.append("What is driving my risk score?")
    prompts.append("What is diabetic retinopathy?")
    return prompts[:4]
