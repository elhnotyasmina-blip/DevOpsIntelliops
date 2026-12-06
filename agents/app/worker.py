"""Worker de traitement asynchrone des livraisons de l'Inbox."""

import logging
import signal
from collections.abc import Callable
from threading import Event

from psycopg import InterfaceError, OperationalError

from app.inbox_outbox.inbox import (
    claim_next,
    mark_failed,
    mark_processed,
)
from app.inbox_outbox.models import InboxRecord

logger = logging.getLogger(__name__)


class PermanentProcessingError(Exception):
    """Erreur de traitement ne necessitant pas de nouvelle tentative."""


def process_next(
    processor: Callable[[InboxRecord], None],
) -> bool:
    """Reserve et traite une livraison disponible."""

    record = claim_next()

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

    try:
        processor(record)

    except PermanentProcessingError:
        updated = mark_failed(
            inbox_id=record.id,
            lock_token=lock_token,
            error_code="PERMANENT_PROCESSING_FAILURE",
            retryable=False,
        )

    except Exception:
        updated = mark_failed(
            inbox_id=record.id,
            lock_token=lock_token,
            error_code="PROCESSING_FAILURE",
            retryable=True,
        )

    else:
        updated = mark_processed(
            inbox_id=record.id,
            lock_token=lock_token,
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
