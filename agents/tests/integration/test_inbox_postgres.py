"""Tests d'integration du repository Inbox avec PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import UUID, uuid4

from app.contracts.event import Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.inbox import (
    claim_next,
    enqueue,
    mark_failed,
    mark_processed,
    recover_expired,
    renew_lease,
)
from app.inbox_outbox.models import InboxRecord, InboxStatus


def insert_delivery(
    dedup_key: str,
    *,
    source: Source = Source.GITLAB,
    payload: dict[str, str] | None = None,
):
    return enqueue(
        source=source,
        dedup_key=dedup_key,
        payload=payload if payload is not None else {"status": "failed"},
        secret_redacted=False,
        received_at=datetime.now(UTC),
    )


def count_deliveries() -> int:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM agents.inbox")
            row = cursor.fetchone()

    assert row is not None
    return int(row[0])


def test_enqueue_new_delivery() -> None:
    result = insert_delivery("delivery:test-001")

    assert result.created is True
    assert count_deliveries() == 1

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT status, attempts, max_attempts,
                       trace_id, payload, secret_redacted
                FROM agents.inbox
                WHERE id = %s
                """,
                (result.id,),
            )
            row = cursor.fetchone()

    assert row is not None
    assert row == (
        "PENDING",
        0,
        5,
        result.trace_id,
        {"status": "failed"},
        False,
    )


def test_duplicate_delivery() -> None:
    first = insert_delivery("delivery:test-002")
    second = insert_delivery("delivery:test-002")

    assert first.created is True
    assert second.created is False
    assert first.id == second.id
    assert first.trace_id == second.trace_id
    assert count_deliveries() == 1


def test_distinct_deliveries() -> None:
    first = insert_delivery("delivery:test-003")
    second = insert_delivery("delivery:test-004")

    assert first.created is True
    assert second.created is True
    assert first.id != second.id
    assert count_deliveries() == 2


def test_same_key_different_sources() -> None:
    first = insert_delivery(
        "delivery:test-005",
        source=Source.GITLAB,
    )
    second = insert_delivery(
        "delivery:test-005",
        source=Source.JENKINS,
    )

    assert first.created is True
    assert second.created is True
    assert first.id != second.id
    assert count_deliveries() == 2


def test_duplicate_preserves_original_payload() -> None:
    first = insert_delivery(
        "delivery:test-006",
        payload={"status": "failed"},
    )
    second = insert_delivery(
        "delivery:test-006",
        payload={"status": "success"},
    )

    assert second.created is False
    assert first.id == second.id

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT payload FROM agents.inbox WHERE id = %s",
                (first.id,),
            )
            row = cursor.fetchone()

    assert row is not None
    assert row[0] == {"status": "failed"}
    assert count_deliveries() == 1


def claim_concurrently() -> list[InboxRecord | None]:
    barrier = Barrier(2)

    def reserve() -> InboxRecord | None:
        barrier.wait(timeout=5)
        return claim_next()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(reserve)
        second = executor.submit(reserve)

        return [
            first.result(timeout=10),
            second.result(timeout=10),
        ]


def test_concurrent_claim_single_delivery() -> None:
    delivery = insert_delivery("delivery:concurrent-001")

    results = claim_concurrently()

    claimed = [
        record for record in results
        if record is not None
    ]

    assert len(claimed) == 1
    assert results.count(None) == 1

    record = claimed[0]

    assert record.id == delivery.id
    assert record.status == InboxStatus.PROCESSING
    assert record.attempts == 1
    assert record.lock_token is not None
    assert record.locked_until is not None


def test_concurrent_claim_distinct_deliveries() -> None:
    first = insert_delivery("delivery:concurrent-002")
    second = insert_delivery("delivery:concurrent-003")

    results = claim_concurrently()

    claimed = [
        record for record in results
        if record is not None
    ]

    assert len(claimed) == 2

    assert {record.id for record in claimed} == {
        first.id,
        second.id,
    }

    assert len({
        record.lock_token for record in claimed
    }) == 2

    for record in claimed:
        assert record.status == InboxStatus.PROCESSING
        assert record.attempts == 1
        assert record.lock_token is not None


def test_claim_skips_locked_delivery() -> None:
    first = insert_delivery("delivery:locked-001")
    second = insert_delivery("delivery:locked-002")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id
                FROM agents.inbox
                WHERE id = %s
                FOR UPDATE
                """,
                (first.id,),
            )

            assert cursor.fetchone() is not None

            claimed = claim_next()

            assert claimed is not None
            assert claimed.id == second.id

    remaining = claim_next()

    assert remaining is not None
    assert remaining.id == first.id


def expire_lease(inbox_id: UUID) -> None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE agents.inbox
                SET locked_until = NOW() - INTERVAL '1 second'
                WHERE id = %s
                """,
                (inbox_id,),
            )


def get_status(inbox_id: UUID) -> InboxStatus:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT status FROM agents.inbox WHERE id = %s",
                (inbox_id,),
            )
            row = cursor.fetchone()

    assert row is not None
    return InboxStatus(row[0])


def test_retry_delay() -> None:
    delivery = insert_delivery("delivery:retry-001")
    record = claim_next()

    assert record is not None
    assert record.lock_token is not None

    assert mark_failed(
        inbox_id=record.id,
        lock_token=record.lock_token,
        error_code="TEST_FAILURE",
        retryable=True,
        retry_delay_seconds=60,
    )

    assert get_status(delivery.id) == InboxStatus.RETRY
    assert claim_next() is None

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE agents.inbox
                SET available_at = NOW() - INTERVAL '1 second'
                WHERE id = %s
                """,
                (delivery.id,),
            )

    retried = claim_next()

    assert retried is not None
    assert retried.id == delivery.id
    assert retried.attempts == 2
    assert retried.lock_token != record.lock_token


def test_attempts_exhausted() -> None:
    delivery = enqueue(
        source=Source.GITLAB,
        dedup_key="delivery:retry-002",
        payload={"status": "failed"},
        secret_redacted=False,
        received_at=datetime.now(UTC),
        max_attempts=1,
    )

    record = claim_next()

    assert record is not None
    assert record.lock_token is not None

    assert mark_failed(
        inbox_id=record.id,
        lock_token=record.lock_token,
        error_code="TEST_FAILURE",
        retryable=True,
    )

    assert get_status(delivery.id) == InboxStatus.DEAD
    assert claim_next() is None


def test_permanent_failure() -> None:
    delivery = insert_delivery("delivery:retry-003")
    record = claim_next()

    assert record is not None
    assert record.lock_token is not None

    assert mark_failed(
        inbox_id=record.id,
        lock_token=record.lock_token,
        error_code="PERMANENT_FAILURE",
        retryable=False,
    )

    assert get_status(delivery.id) == InboxStatus.DEAD
    assert claim_next() is None


def test_recover_expired_lease() -> None:
    delivery = insert_delivery("delivery:expired-001")
    record = claim_next()

    assert record is not None

    expire_lease(record.id)

    assert recover_expired() == 1
    assert get_status(delivery.id) == InboxStatus.RETRY

    retried = claim_next()

    assert retried is not None
    assert retried.id == delivery.id
    assert retried.attempts == 2
    assert retried.lock_token != record.lock_token


def test_expired_lease_attempts_exhausted() -> None:
    delivery = enqueue(
        source=Source.GITLAB,
        dedup_key="delivery:expired-002",
        payload={"status": "failed"},
        secret_redacted=False,
        received_at=datetime.now(UTC),
        max_attempts=1,
    )

    record = claim_next()

    assert record is not None

    expire_lease(record.id)

    assert recover_expired() == 1
    assert get_status(delivery.id) == InboxStatus.DEAD
    assert claim_next() is None


def test_renew_valid_lease() -> None:
    insert_delivery("delivery:renew-001")
    record = claim_next(lease_seconds=60)

    assert record is not None
    assert record.lock_token is not None
    assert record.locked_until is not None

    assert renew_lease(
        inbox_id=record.id,
        lock_token=record.lock_token,
        lease_seconds=120,
    )

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT locked_until, attempts, lock_token
                FROM agents.inbox
                WHERE id = %s
                """,
                (record.id,),
            )
            row = cursor.fetchone()

    assert row is not None
    assert row[0] > record.locked_until
    assert row[1] == record.attempts
    assert row[2] == record.lock_token

    assert recover_expired() == 0


def test_renew_expired_lease() -> None:
    insert_delivery("delivery:renew-002")
    record = claim_next()

    assert record is not None
    assert record.lock_token is not None

    expire_lease(record.id)

    assert not renew_lease(
        inbox_id=record.id,
        lock_token=record.lock_token,
    )

    assert not mark_processed(
        inbox_id=record.id,
        lock_token=record.lock_token,
    )


def test_invalid_and_stale_lock_tokens() -> None:
    insert_delivery("delivery:token-001")
    first = claim_next()

    assert first is not None
    assert first.lock_token is not None

    assert not renew_lease(
        inbox_id=first.id,
        lock_token=uuid4(),
    )

    expire_lease(first.id)

    assert recover_expired() == 1

    second = claim_next()

    assert second is not None
    assert second.lock_token is not None
    assert second.lock_token != first.lock_token

    assert not renew_lease(
        inbox_id=first.id,
        lock_token=first.lock_token,
    )

    assert not mark_processed(
        inbox_id=first.id,
        lock_token=first.lock_token,
    )

    assert not mark_failed(
        inbox_id=first.id,
        lock_token=first.lock_token,
        error_code="STALE_WORKER",
    )

    assert mark_processed(
        inbox_id=second.id,
        lock_token=second.lock_token,
    )

    assert get_status(second.id) == InboxStatus.PROCESSED
