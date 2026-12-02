"""Idempotence : un même événement (même origin_id) n'est traité qu'une fois."""

from typing import Protocol


class DepotIdempotence(Protocol):
    """Mémoire des origin_id déjà vus. En mémoire pour les tests et PostgreSQL."""

    def marquer(self, origin_id: str) -> bool:
        """Enregistre l'origin_id. Vrai s'il est nouveau, faux s'il était déjà vu."""
        ...


class DepotIdempotenceMemoire:
    """Implémentation en mémoire (tests et développement)."""

    def __init__(self) -> None:
        self._vus: set[str] = set()

    def marquer(self, origin_id: str) -> bool:
        if origin_id in self._vus:
            return False
        self._vus.add(origin_id)
        return True
