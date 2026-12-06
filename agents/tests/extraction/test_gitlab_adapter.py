
"""Tests fonctionnels du GitLabAdapter."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.agents.extraction.adapters.base import CollectionContext
from app.agents.extraction.adapters.gitlab import GitLabAdapter
from app.contracts.event import (
    Environment,
    EventType,
    Flag,
    Severity,
    Source,
    SourceStatus,
)

FIXTURES = Path(__file__).parent / "fixtures" / "gitlab"


def load_capture(
    filename: str,
) -> tuple[dict[str, Any], CollectionContext]:
    """Charge une capture réelle et son contexte de collecte."""
    capture = json.loads(
        (FIXTURES / filename).read_text(encoding="utf-8")
    )

    context = CollectionContext(
        collected_at=datetime.fromisoformat(
            capture["collected_at"]
        ),
        raw_ref=f"fixture:{capture['capture_id']}",
        trace_id=f"trace:{capture['capture_id']}",
        secret_redacted=capture["secret_redacted"],
    )

    return capture["payload"], context


@pytest.fixture
def adapter() -> GitLabAdapter:
    return GitLabAdapter()


def test_real_pipeline(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("pipeline_failed.json")

    events = adapter.normalize(payload, context)

    assert len(events) == 1
    event = events[0]

    assert event.schema_version == "1.0"
    assert event.source == Source.GITLAB
    assert event.component == "intelliops-devsecops-lab"
    assert event.environment == Environment.UNKNOWN
    assert event.event_type == EventType.PIPELINE_FAILURE
    assert event.severity == Severity.UNKNOWN
    assert event.source_status == SourceStatus.NEW
    assert event.log_level is None
    assert event.flags == []

    assert event.origin_id == (
        "gitlab:project:89687416:pipeline:3140206476:failed"
    )

    assert event.timestamp == datetime(
        2026, 12, 1, 22, 24, 21, 540000, tzinfo=UTC
    )

    assert event.collected_at == context.collected_at
    assert event.raw_ref == context.raw_ref
    assert event.trace_id == context.trace_id

    assert event.message == "GitLab pipeline 3140206476 failed"

    assert event.payload == {
        "project_id": 89687416,
        "pipeline_id": 3140206476,
        "branch": "main",
        "commit_sha": "f86a0e207618432564069e66b3ec7836635f4104",
        "status": "failed",
        "duration": 16,
    }


def test_real_job(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")

    events = adapter.normalize(payload, context)

    assert len(events) == 1
    event = events[0]

    assert event.source == Source.GITLAB
    assert event.event_type == EventType.PIPELINE_FAILURE
    assert event.severity == Severity.UNKNOWN

    assert event.origin_id == (
        "gitlab:project:89687416:job:18547708466:failed"
    )

    assert event.timestamp == datetime(
        2026, 12, 1, 22, 24, 20, tzinfo=UTC
    )

    assert event.message == "GitLab job unit_tests failed"

    assert event.payload == {
        "project_id": 89687416,
        "pipeline_id": 3140206476,
        "job_id": 18547708466,
        "job_name": "unit_tests",
        "stage": "test",
        "branch": "main",
        "commit_sha": "f86a0e207618432564069e66b3ec7836635f4104",
        "status": "failed",
        "failure_reason": "script_failure",
        "duration": 6.583343,
    }


def test_stable_identity(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")

    first = adapter.normalize(payload, context)[0]

    second_context = replace(
        context,
        collected_at=context.collected_at + timedelta(minutes=1),
        raw_ref="fixture:second-reception",
        trace_id="trace:second-reception",
    )

    second = adapter.normalize(payload, second_context)[0]

    assert first.id == second.id
    assert first.origin_id == second.origin_id
    assert first.collected_at != second.collected_at


def test_distinct_pipeline_and_job(
    adapter: GitLabAdapter,
) -> None:
    pipeline, pipeline_context = load_capture(
        "pipeline_failed.json"
    )
    job, job_context = load_capture("job_failed.json")

    first = adapter.normalize(pipeline, pipeline_context)[0]
    second = adapter.normalize(job, job_context)[0]

    assert first.id != second.id
    assert first.origin_id != second.origin_id

    assert (
        first.payload["pipeline_id"]
        == second.payload["pipeline_id"]
    )


@pytest.mark.parametrize(
    "status",
    ["success", "running", "pending", "created", "canceled"],
)
def test_ignore_non_failed_pipeline(
    adapter: GitLabAdapter,
    status: str,
) -> None:
    payload, context = load_capture("pipeline_failed.json")
    payload["object_attributes"]["status"] = status

    assert adapter.normalize(payload, context) == []


def test_ignore_successful_job(
    adapter: GitLabAdapter,
) -> None:
    payload, context = load_capture("job_failed.json")
    payload["build_status"] = "success"

    assert adapter.normalize(payload, context) == []


def test_missing_timestamp(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")
    payload.pop("build_finished_at")

    event = adapter.normalize(payload, context)[0]

    assert event.timestamp == context.collected_at
    assert Flag.TIMESTAMP_ESTIMATED in event.flags


@pytest.mark.parametrize(
    "value",
    ["invalid-date", "2026-12-01T22:24:20", 12345],
)
def test_invalid_timestamp(
    adapter: GitLabAdapter,
    value: Any,
) -> None:
    payload, context = load_capture("job_failed.json")
    payload["build_finished_at"] = value

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)


def test_redaction_flag(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")
    context = replace(context, secret_redacted=True)

    event = adapter.normalize(payload, context)[0]

    assert Flag.SECRET_REDACTED in event.flags


def test_combined_flags(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")
    payload.pop("build_finished_at")
    context = replace(context, secret_redacted=True)

    event = adapter.normalize(payload, context)[0]

    assert set(event.flags) == {
        Flag.SECRET_REDACTED,
        Flag.TIMESTAMP_ESTIMATED,
    }


@pytest.mark.parametrize("value", [None, 0, -1, True, "123"])
def test_invalid_job_id(
    adapter: GitLabAdapter,
    value: Any,
) -> None:
    payload, context = load_capture("job_failed.json")
    payload["build_id"] = value

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)


@pytest.mark.parametrize("status", [None, "invalid", 42])
def test_invalid_status(
    adapter: GitLabAdapter,
    status: Any,
) -> None:
    payload, context = load_capture("job_failed.json")
    payload["build_status"] = status

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)


def test_unsupported_event(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")
    payload["object_kind"] = "push"

    with pytest.raises(ValueError):
        adapter.normalize(payload, context)


def test_payload_allowlist(adapter: GitLabAdapter) -> None:
    payload, context = load_capture("job_failed.json")

    expected = adapter.normalize(payload, context)[0]

    payload["unexpected_field"] = "UNEXPECTED_TEST_VALUE"
    payload["variables"] = [{"key": "EXAMPLE", "value": "test"}]

    actual = adapter.normalize(payload, context)[0]

    assert actual.payload == expected.payload
    assert actual == expected
