"""Validation de la chaîne d'ingestion Trivy avec PostgreSQL."""

import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agents.extraction.normalization import normalize_delivery
from app.config import settings
from app.contracts.event import EventType, Flag, Severity, Source
from app.inbox_outbox.database import get_connection
from app.inbox_outbox.inbox import claim_next
from app.main import app
from tests.webhook_helpers import (
    OTHER_KEY,
    entetes_signes,
    secret_de,
)

client = TestClient(app)
URL = "/ingest/trivy"


@pytest.fixture
def trivy_secret_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    monkeypatch.setattr(
        settings,
        "webhook_secrets_dir",
        str(tmp_path),
    )

    (tmp_path / "trivy").write_text(
        secret_de(),
        encoding="utf-8",
    )

    return tmp_path


@pytest.fixture
def report() -> dict[str, Any]:
    return {
        "SchemaVersion": 2,
        "ArtifactName": "registry.example/payment-api:1.4.0",
        "ArtifactType": "container_image",
        "Results": [
            {
                "Target": "payment-api (debian 13)",
                "Class": "os-pkgs",
                "Type": "debian",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-2099-0001",
                        "PkgName": "package-a",
                        "InstalledVersion": "1.0.0",
                        "FixedVersion": "1.0.1",
                        "Severity": "CRITICAL",
                    },
                    {
                        "VulnerabilityID": "CVE-2099-0002",
                        "PkgName": "package-b",
                        "InstalledVersion": "2.0.0",
                        "FixedVersion": "",
                        "Severity": "HIGH",
                    },
                ],
            },
        ],
    }


def send_report(
    report: dict[str, Any],
    delivery_id: str = "msg_trivy_001",
    **kwargs,
):
    body = json.dumps(report).encode("utf-8")

    headers = entetes_signes(
        body,
        identifiant=delivery_id,
        **kwargs,
    )

    headers["Content-Type"] = "application/json"

    return client.post(
        URL,
        content=body,
        headers=headers,
    )


def count_records() -> int:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM agents.inbox"
        ).fetchone()

    assert row is not None
    return int(row[0])


def test_complete_ingestion(
    trivy_secret_dir,
    report,
):
    response = send_report(report)

    assert response.status_code == 202

    result = response.json()

    assert result["status"] == "accepted"
    assert result["source"] == "trivy"
    assert result["total"] == 2
    assert result["created"] == 2
    assert result["duplicates"] == 0
    assert count_records() == 2

    events = []

    for _ in range(2):
        record = claim_next()

        assert record is not None
        assert record.source == Source.TRIVY
        assert record.attempts == 1

        normalized = normalize_delivery(record)

        assert len(normalized) == 1

        event = normalized[0]

        assert event.trace_id == str(record.trace_id)
        assert event.raw_ref == f"inbox:{record.id}"
        assert event.source == Source.TRIVY
        assert event.event_type == EventType.VULNERABILITY
        assert event.component == "payment-api"
        assert Flag.TIMESTAMP_ESTIMATED in event.flags

        events.append(event)

    assert len({event.id for event in events}) == 2

    assert {event.severity for event in events} == {
        Severity.HIGH,
        Severity.CRITICAL,
    }

    assert {
        event.payload["cve_id"] for event in events
    } == {
        "CVE-2099-0001",
        "CVE-2099-0002",
    }

    assert claim_next() is None


def test_duplicate_report(
    trivy_secret_dir,
    report,
):
    first = send_report(report)
    second = send_report(report)

    assert first.status_code == 202
    assert second.status_code == 202

    original = first.json()
    duplicate = second.json()

    assert duplicate["created"] == 0
    assert duplicate["duplicates"] == 2
    assert count_records() == 2

    for a, b in zip(
        original["items"],
        duplicate["items"],
        strict=True,
    ):
        assert a["inbox_id"] == b["inbox_id"]
        assert a["trace_id"] == b["trace_id"]
        assert b["duplicate"] is True


def test_new_scan(
    trivy_secret_dir,
    report,
):
    first = send_report(report, "msg_scan_001")
    second = send_report(report, "msg_scan_002")

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["created"] == 2
    assert count_records() == 4


def test_empty_report(
    trivy_secret_dir,
    report,
):
    report["Results"] = []

    response = send_report(report)

    assert response.status_code == 202

    assert response.json() == {
        "status": "accepted",
        "source": "trivy",
        "total": 0,
        "created": 0,
        "duplicates": 0,
        "items": [],
    }

    assert count_records() == 0


def test_unsigned_report(
    trivy_secret_dir,
    report,
):
    response = client.post(URL, json=report)

    assert response.status_code == 401
    assert count_records() == 0


def test_invalid_signature(
    trivy_secret_dir,
    report,
):
    response = send_report(report, cle=OTHER_KEY)

    assert response.status_code == 401
    assert count_records() == 0


def test_expired_signature(
    trivy_secret_dir,
    report,
):
    response = send_report(
        report,
        horodatage=int(time.time()) - 600,
    )

    assert response.status_code == 401
    assert count_records() == 0


def test_modified_body(
    trivy_secret_dir,
    report,
):
    body = json.dumps(report).encode()

    headers = entetes_signes(body)
    headers["Content-Type"] = "application/json"

    response = client.post(
        URL,
        content=body + b" ",
        headers=headers,
    )

    assert response.status_code == 401
    assert count_records() == 0


def test_invalid_report(
    trivy_secret_dir,
    report,
):
    report["SchemaVersion"] = 99

    response = send_report(report)

    assert response.status_code == 422
    assert count_records() == 0


def test_invalid_vulnerability_rejects_batch(
    trivy_secret_dir,
    report,
):
    vulnerabilities = report["Results"][0]["Vulnerabilities"]

    del vulnerabilities[1]["PkgName"]

    response = send_report(report)

    assert response.status_code == 422
    assert count_records() == 0


def test_invalid_json(trivy_secret_dir):
    body = b'{"invalid":'

    headers = entetes_signes(body)
    headers["Content-Type"] = "application/json"

    response = client.post(
        URL,
        content=body,
        headers=headers,
    )

    assert response.status_code == 422
    assert count_records() == 0


def test_unsupported_content_type(
    trivy_secret_dir,
    report,
):
    body = json.dumps(report).encode()

    headers = entetes_signes(body)
    headers["Content-Type"] = "text/plain"

    response = client.post(
        URL,
        content=body,
        headers=headers,
    )

    assert response.status_code == 415
    assert count_records() == 0


def test_body_size_limit(
    trivy_secret_dir,
    report,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "ingestion_max_body_bytes",
        100,
    )

    response = send_report(report)

    assert response.status_code == 413
    assert count_records() == 0


def test_secret_redaction(
        trivy_secret_dir,
        report,
):
    report["password"] = "example-sensitive-value"  # noqa: S105

    response = send_report(report)

    assert response.status_code == 202

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT payload, secret_redacted
            FROM agents.inbox
            """
        ).fetchall()

    assert len(rows) == 2

    for payload, redacted in rows:
        assert redacted is True
        assert "password" not in payload
        assert "example-sensitive-value" not in json.dumps(payload)


def test_database_unavailable(
    trivy_secret_dir,
    report,
    monkeypatch,
):
    from psycopg import OperationalError

    def unavailable(**kwargs):
        raise OperationalError("Database unavailable")

    monkeypatch.setattr(
        "app.api.ingest.enqueue_many",
        unavailable,
    )

    response = send_report(report)

    assert response.status_code == 503
    assert count_records() == 0


def test_single_trivy_route():
    from app.api.ingest import router as ingest_router
    from app.api.reception import router as reception_router

    routes = [
        route
        for router in (ingest_router, reception_router)
        for route in router.routes
        if getattr(route, "path", None) == URL
        and "POST" in (getattr(route, "methods", None) or set())
    ]

    assert len(routes) == 1

    operation = app.openapi()["paths"][URL]["post"]

    assert operation["operationId"] == (
        "receive_trivy_event_ingest_trivy_post"
    )
    assert "202" in operation["responses"]
