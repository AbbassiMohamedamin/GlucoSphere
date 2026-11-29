"""Project Postgres rows into the graph.

Postgres is the source of truth. These writes are:

* **idempotent** - everything MERGEs on the row's UUID, so a retry after a
  partial failure converges rather than duplicating.
* **non-blocking** - called from a background task, and a failure is logged
  rather than raised, because an answer must persist and risk must recompute
  even with the graph down.
* **rebuildable** - ``make reproject`` replays them from Postgres, so losing the
  graph is never losing data.
"""

from __future__ import annotations

from typing import Any

from app.graph.driver import graph

UPSERT_PATIENT = """
MERGE (p:Patient {id: $id})
SET p.age_group  = $age_group,
    p.gender     = $gender,
    p.risk_band  = $risk_band,
    p.created_at = coalesce(p.created_at, datetime())
"""

#: FOLLOWS chains events per patient in time order, which is what makes the
#: timeline a traversal rather than a sort. The chain is built by linking to the
#: patient's latest earlier event at insert time.
RECORD_ANSWER = """
MATCH (p:Patient {id: $patient_id})
MERGE (a:Answer:Event {id: $id})
SET a.value_raw   = $value_raw,
    a.value_norm  = $value_norm,
    a.answered_at = datetime($answered_at),
    a.created_at  = datetime($answered_at),
    a.source      = $source
MERGE (p)-[:RECORDED]->(a)
WITH p, a
MATCH (q:Question {code: $question_code})
MERGE (a)-[:TO]->(q)
WITH p, a
OPTIONAL MATCH (p)-[:RECORDED]->(prev:Event)
WHERE prev.created_at < a.created_at AND prev.id <> a.id
WITH a, prev ORDER BY prev.created_at DESC LIMIT 1
FOREACH (_ IN CASE WHEN prev IS NULL THEN [] ELSE [1] END |
  MERGE (prev)-[:FOLLOWS]->(a))
"""

RECORD_ASSESSMENT = """
MATCH (p:Patient {id: $patient_id})
MERGE (a:Assessment:Event {id: $id})
SET a.tier        = $tier,
    a.probability = $probability,
    a.threshold   = $threshold,
    a.label       = $label,
    a.band        = $band,
    a.created_at  = datetime($created_at)
MERGE (p)-[:RECORDED]->(a)
SET p.risk_band = CASE WHEN $tier = 'lifestyle' THEN $band ELSE p.risk_band END
WITH p, a
OPTIONAL MATCH (p)-[:RECORDED]->(prev:Event)
WHERE prev.created_at < a.created_at AND prev.id <> a.id
WITH a, prev ORDER BY prev.created_at DESC LIMIT 1
FOREACH (_ IN CASE WHEN prev IS NULL THEN [] ELSE [1] END |
  MERGE (prev)-[:FOLLOWS]->(a))
"""

LINK_DRIVERS = """
MATCH (a:Assessment {id: $assessment_id})
UNWIND $drivers AS d
MERGE (f:Feature {name: d.feature})
MERGE (a)-[r:DRIVEN_BY]->(f)
SET r.shap = d.shap, r.direction = d.direction, r.rank = d.rank
"""

RECORD_SCAN = """
MATCH (p:Patient {id: $patient_id})
MERGE (s:Scan:Event {id: $id})
SET s.dr_class   = $dr_class,
    s.severity   = $severity,
    s.confidence = $confidence,
    s.created_at = datetime($created_at)
MERGE (p)-[:RECORDED]->(s)
WITH p, s
MATCH (c:Complication {code: $dr_class})
MERGE (s)-[:INDICATES]->(c)
WITH p, s
OPTIONAL MATCH (p)-[:RECORDED]->(prev:Event)
WHERE prev.created_at < s.created_at AND prev.id <> s.id
WITH s, prev ORDER BY prev.created_at DESC LIMIT 1
FOREACH (_ IN CASE WHEN prev IS NULL THEN [] ELSE [1] END |
  MERGE (prev)-[:FOLLOWS]->(s))
"""

#: Factors are re-derived wholesale rather than patched: a patient who loses
#: weight must *lose* the obesity edge, which an additive MERGE would never do.
REPLACE_FACTORS = """
MATCH (p:Patient {id: $patient_id})
OPTIONAL MATCH (p)-[old:HAS_FACTOR]->(:RiskFactor)
DELETE old
WITH p
UNWIND $factors AS row
MATCH (rf:RiskFactor {code: row.code})
MERGE (p)-[h:HAS_FACTOR]->(rf)
SET h.value        = row.value,
    h.derived_from = row.derived_from,
    h.since        = datetime()
"""

#: The EVIDENCES rules live in the graph (see knowledge.cypher) so the
#: thresholds are not duplicated in Python.
FACTOR_RULES = """
MATCH (f:Feature)-[e:EVIDENCES]->(rf:RiskFactor)
RETURN f.name AS feature, rf.code AS code, e.rule AS rule,
       e.threshold AS threshold, e.values AS values
"""


def upsert_patient(
    patient_id: str, age_group: str | None, gender: int | None,
    risk_band: str | None,
) -> None:
    graph.write(
        UPSERT_PATIENT, id=patient_id, age_group=age_group,
        gender=gender, risk_band=risk_band,
    )


def record_answer(patient_id: str, answer: dict[str, Any]) -> None:
    graph.write(RECORD_ANSWER, patient_id=patient_id, **answer)


def record_assessment(
    patient_id: str, assessment: dict[str, Any], drivers: list[dict[str, Any]]
) -> None:
    statements: list[tuple[str, dict[str, Any]]] = [
        (RECORD_ASSESSMENT, {"patient_id": patient_id, **assessment}),
    ]
    if drivers:
        statements.append((
            LINK_DRIVERS,
            {"assessment_id": assessment["id"], "drivers": drivers},
        ))
    graph.write_many(statements)


def record_scan(patient_id: str, scan: dict[str, Any]) -> None:
    graph.write(RECORD_SCAN, patient_id=patient_id, **scan)


def factor_rules() -> list[dict[str, Any]]:
    return graph.read(FACTOR_RULES)


def replace_factors(patient_id: str, factors: list[dict[str, Any]]) -> None:
    graph.write(REPLACE_FACTORS, patient_id=patient_id, factors=factors)
