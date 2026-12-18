"""Validate real Trivy deliveries without modifying the inbox."""

import argparse
from collections import Counter
from datetime import datetime

from psycopg.rows import dict_row

from app.agents.extraction.normalization import normalize_delivery
from app.contracts.event import Event, EventType, Severity, Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.models import InboxRecord, InboxStatus

EXPECTED = {
    "intelliops/backend:latest": {
        "UNKNOWN": 69,
        "LOW": 1143,
        "MEDIUM": 1652,
        "HIGH": 337,
        "CRITICAL": 7,
    },
    "intelliops/backend:trivy-validation": {
        "UNKNOWN": 67,
        "LOW": 790,
        "MEDIUM": 253,
        "HIGH": 71,
        "CRITICAL": 1,
    },
    "tp-blog-gitlab-cicd-web:latest": {
        "UNKNOWN": 42,
        "LOW": 1156,
        "MEDIUM": 1667,
        "HIGH": 343,
        "CRITICAL": 7,
    },
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", required=True, type=datetime.fromisoformat)
    parser.add_argument("--until", required=True, type=datetime.fromisoformat)
    args = parser.parse_args()

    check(
        args.since.tzinfo is not None
        and args.until.tzinfo is not None
        and args.since < args.until,
        "Invalid time interval",
    )

    with get_connection() as connection:
        connection.execute("SET TRANSACTION READ ONLY")

        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM agents.inbox
                WHERE source = %s
                  AND received_at >= %s
                  AND received_at < %s
                ORDER BY received_at, id
                """,
                (Source.TRIVY.value, args.since, args.until),
            )
            rows = cursor.fetchall()

    expected_total = sum(
        sum(counts.values()) for counts in EXPECTED.values()
    )

    print(f"Persisted deliveries: {len(rows)}")

    check(
        len(rows) == expected_total,
        f"Expected {expected_total} deliveries, got {len(rows)}",
    )

    statuses: Counter[str] = Counter()
    distribution: dict[str, Counter[str]] = {}
    event_ids: set[str] = set()
    origin_ids: set[str] = set()
    trace_ids: set[str] = set()
    delivery_keys: set[str] = set()

    example: Event | None = None

    for row in rows:
        row["source"] = Source(row["source"])
        row["status"] = InboxStatus(row["status"])
        record = InboxRecord(**row)

        statuses[record.status.value] += 1

        check(
            record.status == InboxStatus.PENDING,
            f"Unexpected inbox status: {record.id}",
        )
        check(record.attempts == 0, "Unexpected processing attempt")

        events = normalize_delivery(record)

        check(
            len(events) == 1,
            f"Expected one Event for inbox {record.id}",
        )

        event = Event.model_validate(events[0].model_dump())

        check(event.source == Source.TRIVY, "Invalid source")
        check(
            event.event_type == EventType.VULNERABILITY,
            "Invalid event type",
        )
        check(
            event.trace_id == str(record.trace_id),
            "Trace ID mismatch",
        )
        check(
            event.raw_ref == f"inbox:{record.id}",
            "Raw reference mismatch",
        )
        check(
            event.severity == Severity(record.payload["severity"]),
            "Severity mismatch",
        )

        for event_key, inbox_key in (
            ("cve_id", "vulnerability_id"),
            ("package_name", "package_name"),
            ("installed_version", "installed_version"),
            ("fixed_version", "fixed_version"),
            ("image", "artifact_name"),
            ("target", "target"),
        ):
            check(
                event.payload.get(event_key)
                == record.payload.get(inbox_key),
                f"Payload mismatch: {event_key}",
            )

        image = event.payload["image"]

        distribution.setdefault(image, Counter())
        distribution[image][event.severity.value] += 1

        event_ids.add(str(event.id))
        origin_ids.add(event.origin_id)
        trace_ids.add(event.trace_id)
        delivery_keys.add(record.dedup_key)

        if example is None and event.severity == Severity.CRITICAL:
            example = event

    print("\n=== Distribution by image ===")

    for image, counts in sorted(distribution.items()):
        print(f"\n{image}")
        for severity, count in sorted(counts.items()):
            print(f"  {severity}: {count}")
        print(f"  TOTAL: {sum(counts.values())}")

    check(
        distribution == {
            image: Counter(counts)
            for image, counts in EXPECTED.items()
        },
        "Unexpected severity distribution",
    )

    for name, values in (
        ("Event IDs", event_ids),
        ("Origin IDs", origin_ids),
        ("Trace IDs", trace_ids),
        ("Delivery keys", delivery_keys),
    ):
        print(f"\nUnique {name}: {len(values)}")
        check(
            len(values) == expected_total,
            f"Duplicate {name}",
        )

    print(f"\nInbox statuses: {dict(statuses)}")

    if example is not None:
        print("\n=== Example normalized CRITICAL Event ===")
        print(example.model_dump_json(indent=2))

    print(f"\nNormalized events: {len(event_ids)}")
    print("VALIDATION PASSED")


if __name__ == "__main__":
    main()
