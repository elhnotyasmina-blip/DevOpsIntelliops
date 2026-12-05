"""Gestion des connexions PostgreSQL du service agents."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import Connection

from app.config import settings


@contextmanager
def get_connection() -> Iterator[Connection]:
    """Ouvre une connexion PostgreSQL avec gestion transactionnelle."""
    with psycopg.connect(
        settings.database_url,
        connect_timeout=5,
    ) as connection:
        yield connection
