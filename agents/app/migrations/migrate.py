"""Gestion centralisee des migrations PostgreSQL des agents."""

import logging
import re
from pathlib import Path

from app.inbox_outbox.database import get_connection

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent

MIGRATION_LOCK_ID = 731202601

MIGRATION_PATTERN = re.compile(
    r"(\d{3})_[a-z0-9_]+\.sql"
)


def discover_migrations(directory: Path) -> list[Path]:
    """Identifie et ordonne les migrations SQL."""

    migrations = sorted(directory.glob("*.sql"))
    versions: set[str] = set()

    if not migrations:
        raise ValueError("No SQL migrations found")

    for migration in migrations:
        match = MIGRATION_PATTERN.fullmatch(migration.name)

        if match is None:
            raise ValueError("Invalid migration filename")

        version = match.group(1)

        if version in versions:
            raise ValueError("Duplicate migration version")

        versions.add(version)

    return migrations


def run_migrations(
    directory: Path = MIGRATIONS_DIR,
) -> int:
    """Applique les migrations restantes sous verrou PostgreSQL."""

    migrations = discover_migrations(directory)
    applied_count = 0

    with get_connection() as connection:
        connection.execute(
            "SELECT pg_advisory_lock(%s)",
            (MIGRATION_LOCK_ID,),
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS agents.schema_migrations (
                version VARCHAR(3) PRIMARY KEY,
                filename TEXT NOT NULL UNIQUE,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )

        connection.commit()

        applied = dict(
            connection.execute(
                """
                SELECT version, filename
                FROM agents.schema_migrations
                """
            ).fetchall()
        )

        connection.commit()

        for migration in migrations:
            version = migration.name[:3]

            if version in applied:
                if applied[version] != migration.name:
                    raise ValueError(
                        "Applied migration filename has changed"
                    )

                logger.info(
                    "Migration already applied: %s",
                    migration.name,
                )
                continue

            logger.info(
                "Applying migration: %s",
                migration.name,
            )

            with connection.transaction():
                connection.execute(
                    migration.read_text(encoding="utf-8")
                )

                connection.execute(
                    """
                    INSERT INTO agents.schema_migrations (
                        version,
                        filename
                    )
                    VALUES (%s, %s)
                    """,
                    (version, migration.name),
                )

            applied_count += 1

            logger.info(
                "Migration applied: %s",
                migration.name,
            )

        connection.execute(
            "SELECT pg_advisory_unlock(%s)",
            (MIGRATION_LOCK_ID,),
        )

    return applied_count


def main() -> int:
    """Point d'entree de la commande de migration."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(message)s",
    )

    try:
        applied_count = run_migrations()

    except Exception as exc:
        logger.error(
            "Migration failed (%s)",
            type(exc).__name__,
        )
        return 1

    logger.info(
        "Migrations completed: %d applied",
        applied_count,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
