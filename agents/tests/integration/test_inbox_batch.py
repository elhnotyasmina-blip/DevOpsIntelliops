"""Tests d'integration de la persistance atomique par lot."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from typing import Any

import pytest
from psycopg.errors import CheckViolation

from app.contracts.event import Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.inbox import claim_next, enqueue_many
from app.inbox_outbox.models import EnqueueResult


def make_items() -> list[tuple[str, dict[str, Any]]]:
    return [
        (
            "delivery:scan-001:item:0:0",
            {
                "vulnerability_id": "CVE-2099-0001",
                "package_name": "package-a",
                "severity": "HIGH",
            },
        ),
        (
            "delivery:scan-001:item:0:1",
            {
                "vulnerability_id": "CVE-2099-0002",
                "package_name": "package-b",
                "severity": "CRITICAL",
            },
        ),
        (
            "delivery:scan-001:item:1:0",
            {
                "vulnerability_id": "CVE-2099-0003",
                "package_name": "package-c",
                "severity": "HIGH",
            },
        ),
    ]


def insert_batch(
    items: list[tuple[str, dict[str, Any]]],
) -> list[EnqueueResult]:
    return enqueue_many(
        source=Source.TRIVY,
        items=items,
        secret_redacted=False,
        received_at=datetime.now(UTC),
    )


def count_deliveries() -> int:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM agents.inbox"
        ).fetchone()

    assert row is not None
    return int(row[0])


def test_enqueue_multiple_items() -> None:
    results = insert_batch(make_items())

    assert len(results) == 3
    assert all(result.created for result in results)
    assert len({result.id for result in results}) == 3
    assert len({result.trace_id for result in results}) == 3
    assert count_deliveries() == 3


def test_empty_batch() -> None:
    assert insert_batch([]) == []
    assert count_deliveries() == 0


def test_duplicate_batch() -> None:
    first = insert_batch(make_items())
    second = insert_batch(make_items())

    assert all(not result.created for result in second)
    assert [r.id for r in first] == [r.id for r in second]
    assert [r.trace_id for r in first] == [
        r.trace_id for r in second
    ]
    assert count_deliveries() == 3


def test_batch_with_existing_item() -> None:
    items = make_items()

    first = insert_batch(items[:1])
    results = insert_batch(items)

    assert results[0].created is False
    assert results[0].id == first[0].id
    assert results[1].created is True
    assert results[2].created is True
    assert count_deliveries() == 3


def test_duplicate_preserves_original_payload() -> None:
    items = make_items()
    first = insert_batch(items)

    items[0][1]["severity"] = "LOW"

    second = insert_batch(items)

    assert second[0].created is False

    with get_connection() as connection:
        row = connection.execute(
            "SELECT payload FROM agents.inbox WHERE id = %s",
            (first[0].id,),
        ).fetchone()

    assert row is not None
    assert row[0]["severity"] == "HIGH"


def test_rollback_on_invalid_key() -> None:
    items = make_items()
    items.append(("z" * 257, {"severity": "HIGH"}))

    with pytest.raises(ValueError, match="Invalid deduplication key"):
        insert_batch(items)

    assert count_deliveries() == 0


def test_rollback_on_database_error() -> None:
    items = make_items()

    invalid_payload: Any = ["invalid", "payload"]
    items.append(("zz-invalid-payload", invalid_payload))

    with pytest.raises(CheckViolation):
        insert_batch(items)

    assert count_deliveries() == 0


def test_duplicate_keys_inside_batch() -> None:
    items = make_items()
    items.append(items[0])

    with pytest.raises(ValueError, match="Duplicate keys"):
        insert_batch(items)

    assert count_deliveries() == 0


def test_rollback_preserves_existing_records() -> None:
    items = make_items()
    existing = insert_batch(items[:1])

    items.append(("z" * 257, {"severity": "HIGH"}))

    with pytest.raises(ValueError):
        insert_batch(items)

    assert count_deliveries() == 1

    record = claim_next()

    assert record is not None
    assert record.id == existing[0].id


def test_items_are_independently_claimable() -> None:
    results = insert_batch(make_items())

    claimed_ids = set()

    for _ in range(3):
        record = claim_next()

        assert record is not None
        assert record.source == Source.TRIVY
        assert record.attempts == 1

        claimed_ids.add(record.id)

    assert claimed_ids == {result.id for result in results}
    assert claim_next() is None


def test_results_preserve_input_order() -> None:
    items = list(reversed(make_items()))
    results = insert_batch(items)

    with get_connection() as connection:
        for item, result in zip(items, results, strict=True):
            row = connection.execute(
                "SELECT dedup_key FROM agents.inbox WHERE id = %s",
                (result.id,),
            ).fetchone()

            assert row is not None
            assert row[0] == item[0]


def test_concurrent_duplicate_batches() -> None:
    barrier = Barrier(2)

    def submit() -> list[EnqueueResult]:
        barrier.wait(timeout=5)
        return insert_batch(make_items())

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(submit)
        second = executor.submit(submit)

        results_a = first.result(timeout=15)
        results_b = second.result(timeout=15)

    assert count_deliveries() == 3

    assert [r.id for r in results_a] == [
        r.id for r in results_b
    ]

    assert sum(
        result.created
        for result in results_a + results_b
    ) == 3
