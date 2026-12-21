"""Métriques Prometheus de l'Outbox Notification."""

from collections.abc import Iterator
from typing import Protocol

from prometheus_client.core import GaugeMetricFamily

from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
)

QUEUE_NAME = "notification_outbox"

PENDING_METRIC_NAME = "intelliops_outbox_pending"

COLLECTION_METRIC_NAME = (
    "intelliops_outbox_collection_success"
)


class PendingCounter(Protocol):
    """Interface minimale de comptage des messages Outbox."""

    def count_pending(self) -> int:
        """Retourne le nombre de messages en attente."""
        ...


class OutboxMetricsCollector:
    """Expose les métriques calculées depuis PostgreSQL."""

    def __init__(
        self,
        repository: PendingCounter,
    ) -> None:
        self._repository = repository

    @staticmethod
    def _pending_family() -> GaugeMetricFamily:
        """Construit la métrique de taille de la file."""

        return GaugeMetricFamily(
            PENDING_METRIC_NAME,
            "Messages Outbox dont le traitement reste à terminer.",
            labels=["queue"],
        )

    @staticmethod
    def _collection_family() -> GaugeMetricFamily:
        """Construit la métrique de disponibilité du comptage."""

        return GaugeMetricFamily(
            COLLECTION_METRIC_NAME,
            "Succès de la dernière collecte Outbox (1 ou 0).",
            labels=["queue"],
        )

    def describe(self) -> Iterator[GaugeMetricFamily]:
        """Décrit les métriques sans interroger PostgreSQL."""

        yield self._pending_family()

        yield self._collection_family()

    def collect(self) -> Iterator[GaugeMetricFamily]:
        """Collecte le nombre réel de messages en attente."""

        collection = self._collection_family()

        try:
            count = self._repository.count_pending()

        except OutboxRepositoryError:
            collection.add_metric(
                [QUEUE_NAME],
                0,
            )

            yield collection

            return

        pending = self._pending_family()

        pending.add_metric(
            [QUEUE_NAME],
            count,
        )

        collection.add_metric(
            [QUEUE_NAME],
            1,
        )

        yield pending

        yield collection