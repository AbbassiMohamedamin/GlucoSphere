"""Neo4j driver lifecycle.

The graph is a **derived, rebuildable projection**: Postgres owns every record,
and nodes mirroring a row carry only the ``id`` plus the properties needed for
traversal. The consequence that matters operationally is that the API must keep
working when Neo4j is down - an answer still persists and risk still recomputes,
and only personalisation degrades. Every call site therefore goes through
:meth:`GraphClient.read` / :meth:`GraphClient.write`, which return ``None`` (or
an empty list) instead of raising when ``neo4j_required`` is false.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from neo4j import Driver, GraphDatabase
from neo4j.exceptions import Neo4jError, ServiceUnavailable

from app.config import settings

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).parent / "schema.cypher"
SEED_DIR = Path(__file__).parent / "seed"


class GraphUnavailable(RuntimeError):
    """Raised only when ``settings.neo4j_required`` is true."""


class GraphClient:
    def __init__(self) -> None:
        self._driver: Driver | None = None
        self._error: str | None = None

    # --- lifecycle --------------------------------------------------------- #

    def connect(self) -> None:
        try:
            self._driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                max_connection_lifetime=3600,
            )
            self._driver.verify_connectivity()
            self._error = None
            logger.info("connected to Neo4j at %s", settings.neo4j_uri)
        except Exception as exc:
            self._driver = None
            self._error = str(exc)
            if settings.neo4j_required:
                raise
            logger.warning(
                "Neo4j unavailable (%s). Personalisation is disabled; risk "
                "scoring and answers are unaffected.", exc,
            )

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    @property
    def available(self) -> bool:
        return self._driver is not None

    def describe(self) -> dict[str, Any]:
        if not self.available:
            return {"connected": False, "error": self._error}
        counts = self.read(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n "
            "ORDER BY n DESC"
        )
        return {
            "connected": True,
            "uri": settings.neo4j_uri,
            "node_counts": {row["label"]: row["n"] for row in counts if row["label"]},
        }

    # --- queries ----------------------------------------------------------- #

    def _fail(self, exc: Exception, query: str) -> None:
        logger.warning("graph query failed (%s): %s", exc, query.strip()[:120])
        if settings.neo4j_required:
            raise GraphUnavailable(str(exc)) from exc

    def read(self, query: str, **params: Any) -> list[dict[str, Any]]:
        """Run a read query, returning ``[]`` if the graph is unreachable."""
        if self._driver is None:
            return []
        try:
            with self._driver.session(database=settings.neo4j_database) as session:
                return [record.data() for record in session.run(query, **params)]
        except (ServiceUnavailable, Neo4jError, OSError) as exc:
            self._fail(exc, query)
            return []

    def write(self, query: str, **params: Any) -> list[dict[str, Any]]:
        """Run a write query. Projections are idempotent, so a retry is safe."""
        if self._driver is None:
            return []
        try:
            with self._driver.session(database=settings.neo4j_database) as session:
                return session.execute_write(
                    lambda tx: [r.data() for r in tx.run(query, **params)]
                )
        except (ServiceUnavailable, Neo4jError, OSError) as exc:
            self._fail(exc, query)
            return []

    def write_many(self, statements: list[tuple[str, dict[str, Any]]]) -> bool:
        """Run several statements in ONE transaction. All or nothing."""
        if self._driver is None:
            return False
        try:
            with self._driver.session(database=settings.neo4j_database) as session:
                def unit(tx: Any) -> None:
                    for query, params in statements:
                        tx.run(query, **params)

                session.execute_write(unit)
            return True
        except (ServiceUnavailable, Neo4jError, OSError) as exc:
            self._fail(exc, statements[0][0] if statements else "")
            return False

    # --- schema and seeds -------------------------------------------------- #

    def run_script(self, path: Path) -> tuple[int, int]:
        """Execute a .cypher file statement by statement.

        The driver takes one statement per call, and constraint creation in
        particular cannot be batched, so the file is split on a terminating
        ``;``.

        Comments are stripped **after** splitting, never before. A chunk
        normally begins with the comment block that preceded its statement, so
        discarding chunks that *start* with ``//`` silently throws away the
        statement after every comment — which is exactly the bug that left the
        knowledge graph half-seeded, with no error anywhere.

        Returns ``(applied, failed)``. Failures are logged with the offending
        statement rather than swallowed: a half-applied schema is far worse than
        a loud one.
        """
        if self._driver is None:
            logger.warning("cannot run %s: no graph connection", path.name)
            return 0, 0

        text = path.read_text(encoding="utf-8")
        applied = failed = 0

        for chunk in re.split(r";\s*(?:\n|$)", text):
            body = "\n".join(
                line for line in chunk.splitlines()
                if not line.strip().startswith("//")
            ).strip()
            if not body:
                continue
            try:
                with self._driver.session(database=settings.neo4j_database) as s:
                    s.run(body).consume()
                applied += 1
            except (ServiceUnavailable, Neo4jError, OSError) as exc:
                failed += 1
                logger.error(
                    "%s: statement failed (%s): %s",
                    path.name, exc, body.splitlines()[0][:120],
                )

        level = logger.warning if failed else logger.info
        level("%s: %d statements applied, %d failed", path.name, applied, failed)
        return applied, failed

    def apply_schema(self) -> tuple[int, int]:
        return self.run_script(SCHEMA_PATH)

    def apply_seeds(self) -> dict[str, tuple[int, int]]:
        """Apply the seed files in order.

        knowledge.cypher must run before interventions.cypher, and both must run
        after the question bank, because their EVIDENCES rules MATCH on the
        Feature nodes the bank creates.
        """
        applied: dict[str, tuple[int, int]] = {}
        for name in ("knowledge.cypher", "interventions.cypher"):
            path = SEED_DIR / name
            if path.exists():
                applied[name] = self.run_script(path)
        return applied


graph = GraphClient()
