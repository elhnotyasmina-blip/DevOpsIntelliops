"""Worker de traitement asynchrone des livraisons de l'Inbox."""

import logging
import signal
from collections.abc import Callable
from threading import Event, Thread
from uuid import UUID

from psycopg import InterfaceError, OperationalError

from app.inbox_outbox.inbox import (
    claim_next,
    mark_failed,
    mark_processed,
    recover_expired,
    renew_lease,
)
from app.inbox_outbox.models import InboxRecord
from app.inbox_outbox.retry import compute_retry_delay

logger = logging.getLogger(__name__)

LEASE_SECONDS = 120
HEARTBEAT_INTERVAL = 30


class PermanentProcessingError(Exception):
    """Erreur de traitement ne necessitant pas de nouvelle tentative."""


def maintain_lease(
    *,
    inbox_id: UUID,
    lock_token: UUID,
    stop_event: Event,
    lease_lost: Event,
) -> None:
    """Renouvelle periodiquement la reservation active."""

    while not stop_event.wait(HEARTBEAT_INTERVAL):
        try:
            renewed = renew_lease(
                inbox_id=inbox_id,
                lock_token=lock_token,
                lease_seconds=LEASE_SECONDS,
            )

        except Exception:
            logger.warning(
                "Lease renewal failed: inbox_id=%s",
                inbox_id,
            )
            lease_lost.set()
            return

        if not renewed:
            logger.warning(
                "Lease lost: inbox_id=%s",
                inbox_id,
            )
            lease_lost.set()
            return


def process_next(
    processor: Callable[[InboxRecord], None],
) -> bool:
    """Reserve et traite une livraison disponible."""

    recovered = recover_expired()

    if recovered:
        logger.info(
            "Recovered %s expired deliveries",
            recovered,
        )

    record = claim_next(lease_seconds=LEASE_SECONDS)

    if record is None:
        return False

    lock_token = record.lock_token

    if lock_token is None:
        raise RuntimeError("Missing reservation token")

    logger.info(
        "Delivery claimed: inbox_id=%s trace_id=%s attempt=%s",
        record.id,
        record.trace_id,
        record.attempts,
    )

    heartbeat_stop = Event()
    lease_lost = Event()

    heartbeat = Thread(
        target=maintain_lease,
        kwargs={
            "inbox_id": record.id,
            "lock_token": lock_token,
            "stop_event": heartbeat_stop,
            "lease_lost": lease_lost,
        },
        name=f"heartbeat-{record.id}",
        daemon=True,
    )

    heartbeat.start()

    error_code: str | None = None
    retryable = False

    try:
        processor(record)

    except PermanentProcessingError:
        error_code = "PERMANENT_PROCESSING_FAILURE"

    except Exception:
        error_code = "PROCESSING_FAILURE"
        retryable = True

    finally:
        heartbeat_stop.set()
        heartbeat.join()

    if lease_lost.is_set():
        logger.warning(
            "Processing completed without valid lease confirmation: inbox_id=%s",
            record.id,
        )
        return True

    if error_code is None:
        updated = mark_processed(
            inbox_id=record.id,
            lock_token=lock_token,
        )

    else:
        updated = mark_failed(
            inbox_id=record.id,
            lock_token=lock_token,
            error_code=error_code,
            retryable=retryable,
            retry_delay_seconds=(
                compute_retry_delay(record.attempts)
                if retryable
                else 0
            ),
        )

    if not updated:
        logger.warning(
            "Reservation lost: inbox_id=%s",
            record.id,
        )

    return True


def run_worker(
    processor: Callable[[InboxRecord], None],
    *,
    poll_interval: float = 2.0,
) -> None:
    """Execute la boucle de traitement jusqu'a son arret."""

    if poll_interval <= 0:
        raise ValueError("Invalid polling interval")

    stop_event = Event()

    def stop_handler(
        signum: int,
        frame: object,
    ) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)

    logger.info("Worker started")

    while not stop_event.is_set():
        try:
            processed = process_next(processor)

        except (OperationalError, InterfaceError):
            logger.warning("Inbox temporarily unavailable")
            stop_event.wait(poll_interval)
            continue

        if not processed:
            stop_event.wait(poll_interval)

    logger.info("Worker stopped")


if __name__ == "__main__":
    raise SystemExit(
        "Worker processor not configured: "
        "LangGraph integration required"
    )
