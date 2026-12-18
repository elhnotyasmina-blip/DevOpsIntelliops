"""Tests unitaires de l'adaptateur Trivy."""

from datetime import UTC, datetime, timedelta

import pytest

from app.agents.extraction.adapters.base import CollectionContext
from app.agents.extraction.adapters.trivy import TrivyAdapter
from app.contracts.event import (
    Environment,
    EventType,
    Flag,
    Severity,
    Source,
    SourceStatus,
)


@pytest.fixture
def adapter() -> TrivyAdapter:
    return TrivyAdapter()


@pytest.fixture
def context() -> CollectionContext:
    return CollectionContext(
        collected_at=datetime(2026, 12, 18, 12, 0, tzinfo=UTC),
        raw_ref="inbox:test-trivy",
        trace_id="trace-trivy",
        secret_redacted=False,
    )


@pytest.fixture
def payload() -> dict:
    return {
        "delivery_key": "delivery:scan-001:item:0:0",
        "artifact_name": "registry.example/team/payment-api:1.4.0",
        "artifact_type": "container_image",
        "target": "payment-api (debian 13)",
        "class": "os-pkgs",
        "type": "debian",
        "result_index": 0,
        "vulnerability_index": 0,
        "vulnerability_id": "CVE-2099-0001",
        "package_name": "example-package",
        "installed_version": "1.0.0",
        "fixed_version": "1.0.1",
        "severity": "CRITICAL",
    }


def test_source(adapter, context, payload):
    assert adapter.source == Source.TRIVY

    event = adapter.normalize(payload, context)[0]

    assert event.source == Source.TRIVY
    assert event.event_type == EventType.VULNERABILITY
    assert event.source_status == SourceStatus.NEW
    assert event.environment == Environment.UNKNOWN
    assert event.severity == Severity.CRITICAL
    assert event.component == "payment-api"
    assert event.schema_version == "1.0"


def test_payload_mapping(adapter, context, payload):
    event = adapter.normalize(payload, context)[0]

    assert event.payload["cve_id"] == "CVE-2099-0001"
    assert event.payload["package_name"] == "example-package"
    assert event.payload["installed_version"] == "1.0.0"
    assert event.payload["fixed_version"] == "1.0.1"
    assert event.payload["image"] == payload["artifact_name"]
    assert "kev" not in event.payload


def test_message(adapter, context, payload):
    event = adapter.normalize(payload, context)[0]

    assert event.message == (
        "CVE-2099-0001 detected in package example-package"
    )


def test_traceability(adapter, context, payload):
    event = adapter.normalize(payload, context)[0]

    assert event.trace_id == context.trace_id
    assert event.raw_ref == context.raw_ref
    assert event.collected_at == context.collected_at
    assert event.timestamp == context.collected_at
    assert Flag.TIMESTAMP_ESTIMATED in event.flags


def test_secret_redacted_flag(adapter, context, payload):
    redacted_context = CollectionContext(
        collected_at=context.collected_at,
        raw_ref=context.raw_ref,
        trace_id=context.trace_id,
        secret_redacted=True,
    )

    event = adapter.normalize(payload, redacted_context)[0]

    assert Flag.SECRET_REDACTED in event.flags


def test_stable_identity(adapter, context, payload):
    first = adapter.normalize(payload, context)[0]

    later_context = CollectionContext(
        collected_at=context.collected_at + timedelta(minutes=5),
        raw_ref="inbox:another-reference",
        trace_id="another-trace",
        secret_redacted=False,
    )

    second = adapter.normalize(payload, later_context)[0]

    assert first.id == second.id
    assert first.origin_id == second.origin_id


def test_new_scan_new_identity(adapter, context, payload):
    first = adapter.normalize(payload, context)[0]

    payload["delivery_key"] = "delivery:scan-002:item:0:0"

    second = adapter.normalize(payload, context)[0]

    assert first.id != second.id
    assert first.origin_id != second.origin_id


def test_distinct_items(adapter, context, payload):
    first = adapter.normalize(payload, context)[0]

    payload["delivery_key"] = "delivery:scan-001:item:0:1"

    second = adapter.normalize(payload, context)[0]

    assert first.id != second.id


@pytest.mark.parametrize(
    ("image", "expected"),
    [
        ("nginx:alpine", "nginx"),
        ("registry.example:5000/team/shop-api:latest", "shop-api"),
        ("registry.example/team/api@sha256:abcdef", "api"),
        ("alpine", "alpine"),
    ],
)
def test_component_extraction(
    adapter, context, payload, image, expected,
):
    payload["artifact_name"] = image

    event = adapter.normalize(payload, context)[0]

    assert event.component == expected


def test_long_component(adapter, context, payload):
    payload["artifact_name"] = "a" * 150

    event = adapter.normalize(payload, context)[0]

    assert len(event.component) == 100


def test_missing_fixed_version(adapter, context, payload):
    payload["fixed_version"] = None

    event = adapter.normalize(payload, context)[0]

    assert event.payload["fixed_version"] is None


@pytest.mark.parametrize(
    "field",
    [
        "delivery_key",
        "artifact_name",
        "vulnerability_id",
        "package_name",
        "installed_version",
    ],
)
def test_missing_required_field(
    adapter, context, payload, field,
):
    del payload[field]

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)


def test_invalid_severity(adapter, context, payload):
    payload["severity"] = "INVALID"

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)
