"""Graph-driven adaptive question selection.

The score is::

    score = information_value x need x jitter

    need   = 1.0                                              never answered
           = 0.7 x min(1, (age_days - ttl_days) / ttl_days)    answered but stale
           = 0.0                                              fresh, or never stale

    jitter = 0.85 + 0.30 x rand()

Two deliberate properties:

* ``need`` is capped at 0.7 for stale answers, so a never-answered question of
  equal information value always outranks a merely stale one. That is what stops
  the engine re-asking yesterday's diet recall while family history is still
  blank.
* ``jitter`` is +/-15%, enough to reshuffle near-ties so the sequence feels
  varied, never enough to promote a low-value question above a high-value one.
"""

from __future__ import annotations

from typing import Any

from app.graph.driver import graph

#: Returns a batch so the bot can queue questions without a round trip each.
NEXT_QUESTIONS = """
MATCH (q:Question)
WHERE q.is_active = true AND q.tier IN $tiers
OPTIONAL MATCH (:Patient {id: $patient_id})-[:RECORDED]->(a:Answer)-[:TO]->(q)
WITH q, max(a.answered_at) AS last_answered
WITH q, last_answered,
     CASE WHEN last_answered IS NULL THEN null
          ELSE duration.inDays(last_answered, datetime()).days END AS age_days
WITH q, last_answered, age_days,
     CASE
       WHEN last_answered IS NULL THEN 1.0
       WHEN q.ttl_days IS NULL    THEN 0.0
       WHEN age_days > q.ttl_days THEN
         0.7 * CASE
                 WHEN toFloat(age_days - q.ttl_days) / q.ttl_days > 1.0 THEN 1.0
                 ELSE toFloat(age_days - q.ttl_days) / q.ttl_days
               END
       ELSE 0.0
     END AS need
WHERE need > 0
RETURN q.code             AS code,
       q.text             AS text,
       q.topic            AS topic,
       q.answer_type      AS answer_type,
       q.options          AS options,
       q.unit             AS unit,
       q.minimum          AS minimum,
       q.maximum          AS maximum,
       q.help_text        AS help_text,
       q.information_value AS information_value,
       need               AS need,
       q.information_value * need * (0.85 + 0.30 * rand()) AS score,
       last_answered IS NULL AS is_new,
       last_answered      AS last_answered
ORDER BY score DESC
LIMIT $limit
"""

#: Weighted completeness: answering a high-value question must visibly move the
#: progress bar, which a plain count would not do.
COMPLETENESS = """
MATCH (q:Question)
WHERE q.is_active = true AND q.tier IN $tiers
OPTIONAL MATCH (:Patient {id: $patient_id})-[:RECORDED]->(a:Answer)-[:TO]->(q)
WITH q, max(a.answered_at) AS last_answered
WITH q, last_answered,
     CASE WHEN last_answered IS NULL THEN false
          WHEN q.ttl_days IS NULL    THEN true
          ELSE duration.inDays(last_answered, datetime()).days <= q.ttl_days
     END AS fresh
RETURN sum(q.information_value)                                    AS total_value,
       sum(CASE WHEN fresh THEN q.information_value ELSE 0.0 END)   AS answered_value,
       count(q)                                                     AS total_count,
       sum(CASE WHEN fresh THEN 1 ELSE 0 END)                       AS answered_count
"""

UPSERT_QUESTIONS = """
UNWIND $rows AS row
MERGE (q:Question {code: row.code})
SET q.text               = row.text,
    q.topic              = row.topic,
    q.answer_type        = row.answer_type,
    q.options            = row.options,
    q.unit               = row.unit,
    q.minimum            = row.minimum,
    q.maximum            = row.maximum,
    q.ttl_days           = row.ttl_days,
    q.information_value  = row.information_value,
    q.help_text          = row.help_text,
    q.is_active          = row.is_active,
    q.alert_on_publish   = row.alert_on_publish,
    q.order_hint         = row.order_hint,
    q.tier               = row.tier
WITH q, row
WHERE row.feature IS NOT NULL
MERGE (f:Feature {name: row.feature})
  ON CREATE SET f.kind = row.feature_kind, f.unit = row.unit, f.tier = row.tier
MERGE (q)-[:FILLS]->(f)
"""

#: Pushed after every retrain so the bank re-ranks itself. ``source`` stamps the
#: model version, which is how a stale ranking becomes visible rather than silent.
UPDATE_INFORMATION_VALUES = """
UNWIND $rows AS row
MATCH (q:Question)-[:FILLS]->(f:Feature {name: row.feature})
SET q.information_value = row.value,
    q.information_value_source = $source,
    f.information_value = row.value
RETURN count(q) AS updated
"""

DEACTIVATE_MISSING = """
MATCH (q:Question)
WHERE NOT q.code IN $codes
SET q.is_active = false
RETURN count(q) AS deactivated
"""


def next_questions(
    patient_id: str, tiers: list[str], limit: int
) -> list[dict[str, Any]]:
    return graph.read(
        NEXT_QUESTIONS, patient_id=patient_id, tiers=tiers, limit=limit
    )


def completeness(patient_id: str, tiers: list[str]) -> dict[str, Any] | None:
    rows = graph.read(COMPLETENESS, patient_id=patient_id, tiers=tiers)
    return rows[0] if rows else None


def upsert_questions(rows: list[dict[str, Any]]) -> None:
    graph.write(UPSERT_QUESTIONS, rows=rows)


def update_information_values(
    values: dict[str, float], source: str
) -> list[dict[str, Any]]:
    rows = [{"feature": feature, "value": float(value)}
            for feature, value in values.items()]
    return graph.write(UPDATE_INFORMATION_VALUES, rows=rows, source=source)
