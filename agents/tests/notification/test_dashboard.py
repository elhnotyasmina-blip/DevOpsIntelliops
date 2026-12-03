
"""Tests du canal Dashboard."""

from uuid import uuid4

import pytest

from app.agents.notification.channels.dashboard import DashboardChannel
from app.contracts.notification import Channel, Notification


@pytest.fixture
def dashboard_notification() -> Notification:
    return Notification(
        incident_id=uuid4(),
        incident_version=1,
        channel=Channel.DASHBOARD,
        recipients=["admin@intelliops.com"],
        subject="Incident critique",
        message="Un incident critique a été détecté.",
        trace_id="trace-dashboard-001",
    )


@pytest.mark.asyncio
async def test_envoi_dashboard_reussi(
    dashboard_notification: Notification,
) -> None:
    channel = DashboardChannel()

    result = await channel.send(dashboard_notification)

    assert result is True


@pytest.mark.asyncio
async def test_refuser_notification_autre_canal(
    dashboard_notification: Notification,
) -> None:
    channel = DashboardChannel()

    notification_email = dashboard_notification.model_copy(
        update={"channel": Channel.EMAIL}
    )

    with pytest.raises(ValueError):
        await channel.send(notification_email)
