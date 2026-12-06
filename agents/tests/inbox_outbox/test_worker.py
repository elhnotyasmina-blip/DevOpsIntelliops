from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest
from psycopg import OperationalError

from app import worker
from app.inbox_outbox.models import InboxRecord


@pytest.fixture
def record() -> Mock:
    delivery = Mock(spec=InboxRecord)
    delivery.id = uuid4()
    delivery.trace_id = uuid4()
    delivery.lock_token = uuid4()
    delivery.attempts = 2
    return delivery


@pytest.fixture
def repository(
    monkeypatch: pytest.MonkeyPatch,
    record: Mock,
) -> dict[str, Mock]:
    operations = {
        "recover_expired": Mock(return_value=0),
        "claim_next": Mock(return_value=record),
        "mark_processed": Mock(return_value=True),
        "mark_failed": Mock(return_value=True),
        "renew_lease": Mock(return_value=True),
    }

    for name, operation in operations.items():
        monkeypatch.setattr(worker, name, operation)

    return operations


def test_empty_inbox(
    repository: dict[str, Mock],
) -> None:
    repository["claim_next"].return_value = None
    processor = Mock()

    assert worker.process_next(processor) is False

    processor.assert_not_called()
    repository["mark_processed"].assert_not_called()
    repository["mark_failed"].assert_not_called()


def test_recovery_before_claim(
    repository: dict[str, Mock],
) -> None:
    calls = Mock()
    calls.attach_mock(repository["recover_expired"], "recover")
    calls.attach_mock(repository["claim_next"], "claim")

    repository["recover_expired"].return_value = 1
    repository["claim_next"].return_value = None

    worker.process_next(Mock())

    assert [call[0] for call in calls.mock_calls] == [
        "recover",
        "claim",
    ]


def test_successful_processing(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    processor = Mock()

    assert worker.process_next(processor) is True

    processor.assert_called_once_with(record)
    repository["mark_processed"].assert_called_once_with(
        inbox_id=record.id,
        lock_token=record.lock_token,
    )
    repository["mark_failed"].assert_not_called()


def test_retryable_failure(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    processor = Mock(side_effect=RuntimeError("Test failure"))

    assert worker.process_next(processor) is True

    repository["mark_failed"].assert_called_once_with(
        inbox_id=record.id,
        lock_token=record.lock_token,
        error_code="PROCESSING_FAILURE",
        retryable=True,
        retry_delay_seconds=20,
    )
    repository["mark_processed"].assert_not_called()


def test_permanent_failure(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    processor = Mock(
        side_effect=worker.PermanentProcessingError()
    )

    assert worker.process_next(processor) is True

    repository["mark_failed"].assert_called_once_with(
        inbox_id=record.id,
        lock_token=record.lock_token,
        error_code="PERMANENT_PROCESSING_FAILURE",
        retryable=False,
        retry_delay_seconds=0,
    )
    repository["mark_processed"].assert_not_called()


def test_successful_heartbeat(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    stop_event = Mock(spec=Event)
    stop_event.wait.side_effect = [False, True]
    lease_lost = Event()

    worker.maintain_lease(
        inbox_id=record.id,
        lock_token=record.lock_token,
        stop_event=stop_event,
        lease_lost=lease_lost,
    )

    repository["renew_lease"].assert_called_once_with(
        inbox_id=record.id,
        lock_token=record.lock_token,
        lease_seconds=worker.LEASE_SECONDS,
    )
    assert not lease_lost.is_set()


def test_refused_heartbeat(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    stop_event = Mock(spec=Event)
    stop_event.wait.return_value = False
    lease_lost = Event()

    repository["renew_lease"].return_value = False

    worker.maintain_lease(
        inbox_id=record.id,
        lock_token=record.lock_token,
        stop_event=stop_event,
        lease_lost=lease_lost,
    )

    assert lease_lost.is_set()
    repository["renew_lease"].assert_called_once()


def test_heartbeat_database_failure(
    repository: dict[str, Mock],
    record: Mock,
) -> None:
    stop_event = Mock(spec=Event)
    stop_event.wait.return_value = False
    lease_lost = Event()

    repository["renew_lease"].side_effect = OperationalError()

    worker.maintain_lease(
        inbox_id=record.id,
        lock_token=record.lock_token,
        stop_event=stop_event,
        lease_lost=lease_lost,
    )

    assert lease_lost.is_set()


def test_processing_with_lost_lease(
    monkeypatch: pytest.MonkeyPatch,
    repository: dict[str, Mock],
) -> None:
    heartbeat_finished = Event()

    def lose_lease(**kwargs: Event) -> None:
        kwargs["lease_lost"].set()
        heartbeat_finished.set()

    def processor(record: InboxRecord) -> None:
        assert heartbeat_finished.wait(timeout=2)

    monkeypatch.setattr(worker, "maintain_lease", lose_lease)

    assert worker.process_next(processor) is True

    repository["mark_processed"].assert_not_called()
    repository["mark_failed"].assert_not_called()
