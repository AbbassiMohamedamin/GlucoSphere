"""Cohorts, recommendations, scan explanation and the risk timeline."""

from __future__ import annotations

from typing import Any

from app.config import settings
from app.graph.driver import graph

# --------------------------------------------------------------------------- #
# Patient similarity
# --------------------------------------------------------------------------- #

#: Materialised by a batch job, not computed per request: all-pairs similarity is
#: quadratic. Candidates are restricted to the same age_group/gender bucket
#: first, which is both cheaper and clinically more meaningful than a global
#: nearest neighbour.
BUILD_SIMILARITY = """
MATCH (a:Patient)
WHERE a.age_group IS NOT NULL
MATCH (b:Patient)
WHERE b.id <> a.id
  AND b.age_group = a.age_group
  AND b.gender = a.gender
OPTIONAL MATCH (a)-[:HAS_FACTOR]->(shared:RiskFactor)<-[:HAS_FACTOR]-(b)
WITH a, b, count(shared) AS intersection
OPTIONAL MATCH (a)-[:HAS_FACTOR]->(fa:RiskFactor)
WITH a, b, intersection, count(DISTINCT fa) AS a_count
OPTIONAL MATCH (b)-[:HAS_FACTOR]->(fb:RiskFactor)
WITH a, b, intersection, a_count, count(DISTINCT fb) AS b_count
WITH a, b, intersection, (a_count + b_count - intersection) AS union_size
WHERE union_size > 0 AND intersection > 0
WITH a, b, toFloat(intersection) / union_size AS score
MERGE (a)-[s:SIMILAR_TO]->(b)
SET s.score = score, s.computed_at = datetime()
RETURN count(*) AS edges
"""

DROP_SIMILARITY = """
MATCH (:Patient)-[s:SIMILAR_TO]->(:Patient) DELETE s RETURN count(s) AS removed
"""

#: Aggregates only, and the service refuses to report below min_cohort_size, so
#: an individual peer cannot be re-identified from a comparison.
COHORT_SUMMARY = """
MATCH (me:Patient {id: $patient_id})-[s:SIMILAR_TO]->(peer:Patient)
WITH me, peer, s.score AS sim
ORDER BY sim DESC
LIMIT $max_peers
MATCH (peer)-[:RECORDED]->(pa:Assessment {tier: 'lifestyle'})
WITH me, peer, sim, pa
ORDER BY pa.created_at DESC
WITH me, peer, sim, head(collect(pa.probability)) AS peer_probability
WITH me, collect({sim: sim, p: peer_probability}) AS peers
OPTIONAL MATCH (me)-[:RECORDED]->(ma:Assessment {tier: 'lifestyle'})
WITH peers, ma ORDER BY ma.created_at DESC
WITH peers, head(collect(ma.probability)) AS my_probability
RETURN my_probability                                              AS my_probability,
       size(peers)                                                 AS cohort_size,
       CASE WHEN size(peers) = 0 THEN null
            ELSE reduce(t = 0.0, x IN peers | t + x.p) / size(peers)
       END                                                         AS cohort_mean,
       CASE WHEN size(peers) = 0 THEN null
            ELSE reduce(t = 0.0, x IN peers | t + x.p) / size(peers)
       END                                                         AS cohort_average
"""

#: The honest version of "people like you also...": factors common in the cohort
#: that this patient does NOT have, so nothing is implied about them personally.
COHORT_CONTRASTS = """
MATCH (me:Patient {id: $patient_id})-[s:SIMILAR_TO]->(peer:Patient)
WITH me, peer ORDER BY s.score DESC LIMIT $max_peers
WITH me, collect(peer) AS peers
WHERE size(peers) >= $min_cohort
UNWIND peers AS peer
MATCH (peer)-[:HAS_FACTOR]->(rf:RiskFactor)
WITH me, size(peers) AS n, rf, count(DISTINCT peer) AS peers_with
OPTIONAL MATCH (me)-[mine:HAS_FACTOR]->(rf)
RETURN rf.code                      AS code,
       rf.name                      AS name,
       rf.category                  AS category,
       rf.modifiable                AS modifiable,
       toFloat(peers_with) / n      AS cohort_share,
       mine IS NOT NULL             AS you_have_it
ORDER BY cohort_share DESC
LIMIT 8
"""

# --------------------------------------------------------------------------- #
# Recommendations
# --------------------------------------------------------------------------- #

#: Ranked by the patient's own SHAP attribution x expected effect x an effort
#: discount - that product is what makes this personalised rather than a static
#: tip list. ``trace`` is returned so the UI can show *why*, e.g.
#: "your waist measurement -> central adiposity -> waist-targeted activity".
#:
#: Only modifiable factors are matched, so the app can never suggest acting on
#: age, ethnicity or family history.
RECOMMENDATIONS = """
MATCH (p:Patient {id: $patient_id})-[h:HAS_FACTOR]->(rf:RiskFactor {modifiable: true})
MATCH (rf)-[m:MITIGATED_BY]->(i:Intervention)
OPTIONAL MATCH (i)-[:EXPLAINED_BY]->(c:Content)
OPTIONAL MATCH (p)-[:RECORDED]->(a:Assessment {tier: 'lifestyle'})-[d:DRIVEN_BY]->
               (f:Feature)-[:EVIDENCES]->(rf)
WITH rf, i, m, h,
     collect(DISTINCT {id: c.id, kind: c.kind, title: c.title, slug: c.slug}) AS content,
     coalesce(max(abs(d.shap)), 0.0) AS attribution,
     collect(DISTINCT f.name) AS from_features
RETURN i.code            AS code,
       i.name            AS name,
       i.category         AS category,
       i.effort           AS effort,
       i.description      AS description,
       m.evidence_level   AS evidence_level,
       m.expected_effect  AS expected_effect,
       rf.code            AS because_of,
       rf.name            AS because_of_name,
       h.value            AS your_value,
       from_features      AS from_features,
       [x IN content WHERE x.id IS NOT NULL] AS content,
       ['Your ' + coalesce(head(from_features), 'profile'), rf.name, i.name] AS trace,
       (attribution + 0.05) * m.expected_effect *
         (CASE i.effort WHEN 'low' THEN 1.0 WHEN 'medium' THEN 0.8 ELSE 0.6 END)
                          AS priority
ORDER BY priority DESC
LIMIT $limit
"""

# --------------------------------------------------------------------------- #
# Scan explanation
# --------------------------------------------------------------------------- #

#: Links a predicted retinopathy stage back to the patient's own risk drivers,
#: which is what turns a bare class label into something actionable.
EXPLAIN_SCAN = """
MATCH (p:Patient {id: $patient_id})-[:RECORDED]->(s:Scan {id: $scan_id})
MATCH (s)-[:INDICATES]->(comp:Complication)
OPTIONAL MATCH (comp)-[:NEXT_STAGE]->(next:Complication)
OPTIONAL MATCH (cond:Condition)-[l:LEADS_TO]->(comp)
OPTIONAL MATCH (p)-[:HAS_FACTOR]->(rf:RiskFactor)-[ir:INCREASES_RISK_OF]->(comp)
OPTIONAL MATCH (rf)-[:MITIGATED_BY]->(i:Intervention)
RETURN s.dr_class              AS stage_code,
       comp.name               AS stage_name,
       comp.stage              AS severity,
       comp.description        AS what_it_means,
       s.confidence            AS confidence,
       next.name               AS next_stage,
       next.description        AS next_stage_description,
       max(l.typical_onset_years) AS typical_onset_years,
       [x IN collect(DISTINCT {
          code: rf.code, factor: rf.name, modifiable: rf.modifiable,
          strength: ir.strength
       }) WHERE x.code IS NOT NULL]                  AS your_drivers,
       [x IN collect(DISTINCT {
          code: i.code, name: i.name, category: i.category
       }) WHERE x.code IS NOT NULL][0..4]            AS what_you_can_do
"""

# --------------------------------------------------------------------------- #
# Timeline
# --------------------------------------------------------------------------- #

#: One traversal across all three event kinds, which is what the shared :Event
#: label buys us. ``kind`` is derived from the remaining label.
TIMELINE = """
MATCH (p:Patient {id: $patient_id})-[:RECORDED]->(e:Event)
WHERE e.created_at >= datetime() - duration({days: $days})
OPTIONAL MATCH (e)-[:TO]->(q:Question)
OPTIONAL MATCH (e)-[d:DRIVEN_BY]->(f:Feature)
WITH e, labels(e) AS ls, q,
     [x IN collect({feature: f.name, shap: d.shap, direction: d.direction})
        WHERE x.feature IS NOT NULL][0..5] AS drivers
RETURN [l IN ls WHERE l <> 'Event'][0]  AS kind,
       toString(e.created_at)            AS at,
       e.probability                     AS probability,
       e.band                            AS band,
       e.tier                            AS tier,
       e.dr_class                        AS dr_class,
       e.severity                        AS severity,
       q.text                            AS question,
       e.value_raw                       AS answer,
       drivers                           AS drivers
ORDER BY e.created_at
"""

PATIENT_FACTORS = """
MATCH (p:Patient {id: $patient_id})-[h:HAS_FACTOR]->(rf:RiskFactor)
RETURN rf.code AS code, rf.name AS name, rf.category AS category,
       rf.modifiable AS modifiable, rf.description AS description,
       h.value AS value, h.derived_from AS derived_from
ORDER BY rf.modifiable DESC, rf.category
"""


# --------------------------------------------------------------------------- #
# Python wrappers
# --------------------------------------------------------------------------- #


def rebuild_similarity() -> int:
    """Recompute every SIMILAR_TO edge. Intended for a nightly job or seeding."""
    graph.write(DROP_SIMILARITY)
    rows = graph.write(BUILD_SIMILARITY)
    return int(rows[0]["edges"]) if rows else 0


def cohort(patient_id: str, max_peers: int = 50) -> dict[str, Any]:
    """Cohort comparison, or a reason why it is unavailable.

    Refuses to report below ``min_cohort_size`` peers rather than returning a
    comparison that could identify someone.
    """
    rows = graph.read(COHORT_SUMMARY, patient_id=patient_id, max_peers=max_peers)
    summary = rows[0] if rows else {}
    size = int(summary.get("cohort_size") or 0)
    minimum = settings.min_cohort_size

    if size < minimum:
        return {
            "available": False,
            "cohort_size": size,
            "minimum_cohort_size": minimum,
            "reason": (
                f"Only {size} similar profiles so far. Comparisons are withheld "
                f"below {minimum} to protect privacy."
            ),
        }

    contrasts = graph.read(
        COHORT_CONTRASTS, patient_id=patient_id,
        max_peers=max_peers, min_cohort=minimum,
    )
    mine = summary.get("my_probability")
    mean = summary.get("cohort_mean")
    return {
        "available": True,
        "cohort_size": size,
        "my_probability": mine,
        "cohort_mean": mean,
        "delta": (mine - mean) if mine is not None and mean is not None else None,
        "shared_factors": [row for row in contrasts if row.get("you_have_it")],
        "cohort_only_factors": [
            row for row in contrasts
            if not row.get("you_have_it") and (row.get("cohort_share") or 0) >= 0.4
        ],
    }


def recommendations(patient_id: str, limit: int = 6) -> list[dict[str, Any]]:
    return graph.read(RECOMMENDATIONS, patient_id=patient_id, limit=limit)


def explain_scan(patient_id: str, scan_id: str) -> dict[str, Any] | None:
    rows = graph.read(EXPLAIN_SCAN, patient_id=patient_id, scan_id=scan_id)
    return rows[0] if rows else None


def timeline(patient_id: str, days: int = 180) -> list[dict[str, Any]]:
    return graph.read(TIMELINE, patient_id=patient_id, days=days)


def factors(patient_id: str) -> list[dict[str, Any]]:
    return graph.read(PATIENT_FACTORS, patient_id=patient_id)
