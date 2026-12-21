"""Tests des métriques Prometheus de l'Outbox."""

from unittest.mock import Mock

import pytest
from prometheus_client import (
    CollectorRegistry,
    generate_latest,
)

from app.agents.notification.outbox_metrics import (
    COLLECTION_METRIC_NAME,
    PENDING_METRIC_NAME,
    QUEUE_NAME,
    OutboxMetricsCollector,
)
from app.agents.notification.outbox_repository import (
    OutboxRepositoryError,
    PostgresOutboxRepository,
)


@pytest.fixture
def repository():
    repository = Mock(
        spec=PostgresOutboxRepository,
    )

    repository.count_pending.return_value = 0

    return repository


@pytest.fixture
def registry(repository):
    registry = CollectorRegistry()

    collector = OutboxMetricsCollector(
        repository,
    )

    registry.register(collector)

    return registry


def test_registration_does_not_query_database(
    registry,
    repository,
):
    assert registry is not None

    repository.count_pending.assert_not_called()


@pytest.mark.parametrize(
    "count",
    [0, 1, 7, 250],
)
def test_pending_metric_exposes_repository_count(
    registry,
    repository,
    count,
):
    repository.count_pending.return_value = count

    value = registry.get_sample_value(
        PENDING_METRIC_NAME,
        labels={"queue": QUEUE_NAME},
    )

    assert value == count

    repository.count_pending.assert_called_once()


def test_collection_success_is_one(
    registry,
):
    value = registry.get_sample_value(
        COLLECTION_METRIC_NAME,
        labels={"queue": QUEUE_NAME},
    )

    assert value == 1


def test_pending_metric_is_refreshed_on_each_collection(
    registry,
    repository,
):
    repository.count_pending.side_effect = [
        10,
        3,
        0,
    ]

    values = [
        registry.get_sample_value(
            PENDING_METRIC_NAME,
            labels={"queue": QUEUE_NAME},
        )
        for _ in range(3)
    ]

    assert values == [10, 3, 0]

    assert repository.count_pending.call_count == 3


def test_database_failure_sets_collection_success_to_zero(
    registry,
    repository,
):
    repository.count_pending.side_effect = (
        OutboxRepositoryError(
            "PostgreSQL indisponible.",
        )
    )

    value = registry.get_sample_value(
        COLLECTION_METRIC_NAME,
        labels={"queue": QUEUE_NAME},
    )

    assert value == 0


def test_database_failure_does_not_report_false_zero(
    registry,
    repository,
):
    repository.count_pending.side_effect = (
        OutboxRepositoryError(
            "PostgreSQL indisponible.",
        )
    )

    value = registry.get_sample_value(
        PENDING_METRIC_NAME,
        labels={"queue": QUEUE_NAME},
    )

    assert value is None


def test_metrics_recover_after_database_failure(
    registry,
    repository,
):
    repository.count_pending.side_effect = [
        OutboxRepositoryError(
            "PostgreSQL indisponible.",
        ),
        4,
    ]

    unavailable = generate_latest(
        registry,
    ).decode("utf-8")

    recovered = generate_latest(
        registry,
    ).decode("utf-8")

    assert (
        'intelliops_outbox_collection_success'
        '{queue="notification_outbox"} 0.0'
        in unavailable
    )

    assert (
        'intelliops_outbox_pending'
        '{queue="notification_outbox"} 4.0'
        in recovered
    )

    assert (
        'intelliops_outbox_collection_success'
        '{queue="notification_outbox"} 1.0'
        in recovered
    )


def test_metrics_do_not_expose_exception_details(
    registry,
    repository,
):
    internal_error = (
        "Detail-confidentiel-PostgreSQL"
    )

    repository.count_pending.side_effect = (
        OutboxRepositoryError(
            internal_error,
        )
    )

    output = generate_latest(
        registry,
    ).decode("utf-8")

    assert internal_error not in output


def test_metrics_use_only_fixed_queue_label(
    registry,
    repository,
):
    repository.count_pending.return_value = 5

    families = list(
        registry.collect(),
    )

    assert len(families) == 2

    for family in families:
        assert family.type == "gauge"

        assert len(family.samples) == 1

        assert family.samples[0].labels == {
            "queue": QUEUE_NAME,
        }


def test_independent_registries_do_not_conflict(
    repository,
):
    first_registry = CollectorRegistry()

    second_registry = CollectorRegistry()

    first_registry.register(
        OutboxMetricsCollector(repository),
    )

    second_registry.register(
        OutboxMetricsCollector(repository),
    )

    assert (
        first_registry.get_sample_value(
            PENDING_METRIC_NAME,
            labels={"queue": QUEUE_NAME},
        )
        == 0
    )

    assert (
        second_registry.get_sample_value(
            PENDING_METRIC_NAME,
            labels={"queue": QUEUE_NAME},
        )
        == 0
    )