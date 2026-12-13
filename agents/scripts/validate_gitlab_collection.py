"""Validation en lecture seule des livraisons GitLab reelles."""

import argparse

from psycopg.rows import dict_row

from app.agents.extraction.normalization import normalize_delivery
from app.contracts.event import Event, EventType, Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.models import InboxRecord, InboxStatus


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", required=True)
    parser.add_argument("--until", required=True)
    parser.add_argument("--expected-deliveries", type=int, required=True)
    parser.add_argument("--expected-events", type=int, required=True)
    args = parser.parse_args()

    with get_connection() as connection:
        connection.execute("SET TRANSACTION READ ONLY")

        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM agents.inbox
                WHERE source = %s
                  AND received_at >= %s::timestamptz
                  AND received_at < %s::timestamptz
                ORDER BY received_at, id
                """,
                (Source.GITLAB.value, args.since, args.until),
            )
            rows = cursor.fetchall()

    events: list[Event] = []
    ignored = 0

    print("\n=== NORMALISATION DES LIVRAISONS GITLAB ===\n")

    for index, row in enumerate(rows, start=1):
        row["source"] = Source(row["source"])
        row["status"] = InboxStatus(row["status"])
        record = InboxRecord(**row)

        normalized = normalize_delivery(record)

        kind = record.payload.get("object_kind")
        print(f"Livraison {index:02d} | {kind} | {len(normalized)} Event(s)")

        if not normalized:
            ignored += 1
            continue

        for event in normalized:
            Event.model_validate(event.model_dump())

            if event.trace_id != str(record.trace_id):
                raise AssertionError("Trace ID mismatch")

            if event.raw_ref != f"inbox:{record.id}":
                raise AssertionError("Raw reference mismatch")

            if event.source != Source.GITLAB:
                raise AssertionError("Unexpected source")

            if event.event_type != EventType.PIPELINE_FAILURE:
                raise AssertionError("Unexpected event type")

            events.append(event)

    print("\n=== EVENEMENTS NORMALISES ===\n")

    for event in events:
        print(event.model_dump_json(indent=2))
        print()

    print("=== BILAN ===")
    print(f"Livraisons lues       : {len(rows)}")
    print(f"Livraisons ignorees   : {ignored}")
    print(f"Events produits       : {len(events)}")

    if len(rows) != args.expected_deliveries:
        raise AssertionError("Unexpected delivery count")

    if len(events) != args.expected_events:
        raise AssertionError("Unexpected event count")

    if len({event.id for event in events}) != len(events):
        raise AssertionError("Duplicate Event IDs")

    print("Contrat Event         : OK")
    print("Tracabilite           : OK")
    print("Unicite des Event IDs : OK")
    print("Validation            : SUCCESS")


if __name__ == "__main__":
    main()
