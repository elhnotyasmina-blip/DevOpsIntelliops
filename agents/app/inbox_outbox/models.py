"""Modeles techniques de l'Inbox."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from app.contracts.event import Source


class InboxStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    RETRY = "RETRY"
    DEAD = "DEAD"


@dataclass(frozen=True)
class InboxRecord:
    id: UUID
    source: Source
    dedup_key: str
    payload: dict[str, Any]
    secret_redacted: bool
    trace_id: UUID
    status: InboxStatus
    attempts: int
    max_attempts: int
    received_at: datetime
    available_at: datetime
    locked_until: datetime | None
    lock_token: UUID | None
    processed_at: datetime | None
    last_error: str | None
    updated_at: datetime


@dataclass(frozen=True)
class EnqueueResult:
    id: UUID
    trace_id: UUID
    created: bool
