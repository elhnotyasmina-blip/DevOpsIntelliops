"""Interface commune des adapters de normalisation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.contracts.event import Event, Source


@dataclass(frozen=True)
class CollectionContext:
    """Métadonnées associées à la collecte d'un événement."""

    collected_at: datetime
    raw_ref: str
    trace_id: str
    secret_redacted: bool = False


class EventAdapter(ABC):
    """Contrat commun des adapters de sources DevSecOps."""

    @property
    @abstractmethod
    def source(self) -> Source:
        """Source prise en charge par l'adapter."""
        ...

    @abstractmethod
    def normalize(
        self,
        payload: dict[str, Any],
        context: CollectionContext,
    ) -> list[Event]:
        """Transforme les données natives en événements normalisés."""
        ...