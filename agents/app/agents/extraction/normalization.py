"""Normalisation des livraisons recuperees dans l'Inbox."""

from app.agents.extraction.adapters.base import (
    CollectionContext,
    EventAdapter,
)
from app.agents.extraction.adapters.gitlab import GitLabAdapter
from app.agents.extraction.adapters.trivy import TrivyAdapter
from app.contracts.event import Event, Source
from app.inbox_outbox.models import InboxRecord

ADAPTERS: dict[Source, EventAdapter] = {
    Source.GITLAB: GitLabAdapter(),
    Source.TRIVY: TrivyAdapter(),
}


class UnsupportedSourceError(ValueError):
    """Aucun adapter disponible pour cette source."""


def normalize_delivery(record: InboxRecord) -> list[Event]:
    """Transforme une livraison de l'Inbox en evenements normalises."""

    adapter = ADAPTERS.get(record.source)

    if adapter is None:
        raise UnsupportedSourceError(
            "No adapter available for this source"
        )

    context = CollectionContext(
        collected_at=record.received_at,
        raw_ref=f"inbox:{record.id}",
        trace_id=str(record.trace_id),
        secret_redacted=record.secret_redacted,
    )

    return adapter.normalize(
        payload=record.payload,
        context=context,
    )
