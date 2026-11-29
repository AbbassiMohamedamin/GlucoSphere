"""Container start-up: wait for dependencies, migrate, seed if empty.

Runs before uvicorn in the image's CMD. Everything here is idempotent, so a
container restart is safe and a redeploy does not duplicate data.
"""

from __future__ import annotations

import logging
import os
import time

from sqlalchemy import func, select, text

from app.db.session import SessionLocal, engine
from app.models import Base, User

logging.basicConfig(level=logging.INFO, format="%(levelname)-8s %(message)s")
for noisy in ("neo4j", "neo4j.io", "neo4j.pool"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("entrypoint")

WAIT_SECONDS = int(os.getenv("STARTUP_WAIT_SECONDS", "90"))
AUTO_SEED = os.getenv("AUTO_SEED", "true").lower() in ("1", "true", "yes")
#: Cohort comparisons need at least min_cohort_size (20) peers in the same
#: age/sex bucket, so a small demo population leaves that feature invisible.
#: ~160 fills the buckets; each one runs a real assessment, so it is slow.
DEMO_PATIENTS = int(os.getenv("DEMO_PATIENTS", "160"))


def wait_for_database(timeout: int = WAIT_SECONDS) -> bool:
    """Compose's healthcheck already gates this, but a slow first boot can
    still beat it, so poll rather than crash-loop."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            logger.info("database is ready")
            return True
        except Exception as exc:
            logger.info("waiting for database (%s)", type(exc).__name__)
            time.sleep(3)
    logger.error("database did not become ready within %ds", timeout)
    return False


def migrate() -> None:
    """Apply Alembic migrations, falling back to create_all.

    The fallback matters on a first boot where no revision exists yet; it keeps
    a fresh clone runnable with one command.
    """
    try:
        from alembic import command
        from alembic.config import Config

        config = Config("/srv/backend/alembic.ini")
        config.set_main_option("script_location", "/srv/backend/alembic")
        command.upgrade(config, "head")
        logger.info("alembic migrations applied")
    except Exception as exc:
        logger.warning("alembic unavailable (%s); creating tables directly", exc)
        Base.metadata.create_all(engine)


def seed_if_empty() -> None:
    with SessionLocal() as db:
        users = db.scalar(select(func.count(User.id))) or 0
    if users:
        logger.info("database already has %d users; skipping seed", users)
        return
    if not AUTO_SEED:
        logger.info("AUTO_SEED is off; not seeding")
        return

    logger.info("empty database: seeding")
    import sys

    from app import seed

    argv = sys.argv
    sys.argv = ["seed", "--demo-patients", str(DEMO_PATIENTS)]
    try:
        seed.main()
    except Exception:
        logger.exception("seeding failed; the API will start with an empty database")
    finally:
        sys.argv = argv


def main() -> None:
    if not wait_for_database():
        raise SystemExit(1)
    migrate()
    seed_if_empty()


if __name__ == "__main__":
    main()
