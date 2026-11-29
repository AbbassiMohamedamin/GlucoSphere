"""Rebuild the Neo4j projection from Postgres.

The graph is derived data. This replays every patient, answer, assessment and
scan into it, which makes a graph loss recoverable and lets the schema change
without a migration: wipe the projection, change the shape, replay.

Only projected nodes are removed. The question bank, knowledge graph and
intervention graph are re-seeded from their Cypher files instead.
"""

from __future__ import annotations

import argparse
import logging

from app.db.session import SessionLocal
from app.graph.driver import graph
from app.graph.repositories import personalization
from app.ml.registry import registry
from app.services import graph_sync
from app.services import questions as question_service

logging.basicConfig(level=logging.INFO, format="%(levelname)-8s %(message)s")
for noisy in ("neo4j", "neo4j.io", "neo4j.pool"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("reproject")

WIPE_PROJECTION = """
MATCH (n)
WHERE n:Patient OR n:Answer OR n:Assessment OR n:Scan OR n:Event
DETACH DELETE n
RETURN count(n) AS removed
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-existing", action="store_true",
                        help="do not wipe the projection first")
    args = parser.parse_args()

    graph.connect()
    if not graph.available:
        raise SystemExit("Neo4j is not reachable; nothing to reproject")

    graph.apply_schema()
    registry.load()

    if not args.keep_existing:
        removed = graph.write(WIPE_PROJECTION)
        logger.info("removed %s projected nodes",
                    removed[0]["removed"] if removed else 0)

    with SessionLocal() as db:
        question_service.push_bank_to_graph(db)
        logger.info("question bank pushed")
        # Re-seeded after the bank, because the EVIDENCES rules MATCH on the
        # Feature nodes the bank creates.
        for name, (ok, bad) in graph.apply_seeds().items():
            if bad:
                logger.error("%s: %d statements FAILED", name, bad)
            else:
                logger.info("%s: %d statements applied", name, ok)

        totals = graph_sync.project_all(db)
        logger.info("projected: %s", graph_sync.summarise(totals))

    edges = personalization.rebuild_similarity()
    logger.info("similarity graph: %d edges", edges)
    graph.close()
    logger.info("reprojection complete")


if __name__ == "__main__":
    main()
