
"""Tests du routeur de notifications de l'Agent 3."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.agents.notification.channels.base import NotificationChannel
from app.agents.notification.router import NotificationRouter
from app.contracts.notification import (
    Channel,
    DeliveryStatus,
    Notification,
)


@pytest.fixture
def notification() -> Notification:
    return Notification(
        incident_id=uuid4(),
        incident_version=1,
        channel=Channel.EMAIL,
        recipients=["admin@intelliops.com"],
        subject="Incident critique",
        message="Un incident critique a été détecté.",
        trace_id="trace-router-001",
    )


@pytest.mark.asyncio
async def test_envoi_reussi_des_premiere_tentative(notification):
    channel = AsyncMock(spec=NotificationChannel)
    channel.send.return_value = True

    router = NotificationRouter(channels={Channel.EMAIL: channel})
    result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.SENT
    assert result.attempts == 1
    assert result.sent_at is not None
    channel.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_trois_tentatives_apres_trois_echecs(notification):
    channel = AsyncMock(spec=NotificationChannel)
    channel.send.return_value = False

    router = NotificationRouter(
        channels={Channel.EMAIL: channel},
        retry_delays=(0, 0),
    )
    result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.FAILED
    assert result.attempts == 3
    assert channel.send.await_count == 3


@pytest.mark.asyncio
async def test_reussite_a_la_deuxieme_tentative(notification):
    channel = AsyncMock(spec=NotificationChannel)
    channel.send.side_effect = [False, True]

    router = NotificationRouter(
        channels={Channel.EMAIL: channel},
        retry_delays=(0, 0),
    )
    result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.SENT
    assert result.attempts == 2
    assert channel.send.await_count == 2


@pytest.mark.asyncio
async def test_canal_non_configure(notification):
    router = NotificationRouter(channels={})
    result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.FAILED


@pytest.mark.asyncio
async def test_delais_croissants_entre_les_tentatives(notification):
    from unittest.mock import patch

    channel = AsyncMock(spec=NotificationChannel)
    channel.send.return_value = False

    router = NotificationRouter(
        channels={Channel.EMAIL: channel},
        retry_delays=(1.0, 2.0),
    )

    with patch(
        "app.agents.notification.router.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.FAILED
    assert mock_sleep.await_count == 2
    assert mock_sleep.await_args_list[0].args == (1.0,)
    assert mock_sleep.await_args_list[1].args == (2.0,)


@pytest.mark.asyncio
async def test_exception_pendant_envoi(notification):
    channel = AsyncMock(spec=NotificationChannel)
    channel.send.side_effect = [
        RuntimeError("Erreur réseau"),
        True,
    ]

    router = NotificationRouter(
        channels={Channel.EMAIL: channel},
        retry_delays=(0, 0),
    )
    result = await router.send(notification)

    assert result.delivery_status == DeliveryStatus.SENT
    assert result.attempts == 2
    assert channel.send.await_count == 2


@pytest.mark.asyncio
async def test_fallback_immediat_pour_incident_critique(notification):
    primary = AsyncMock(spec=NotificationChannel)
    primary.send.return_value = False

    secondary = AsyncMock(spec=NotificationChannel)
    secondary.send.return_value = True

    router = NotificationRouter(
        channels={
            Channel.EMAIL: primary,
            Channel.TEAMS: secondary,
        },
        fallback_channels={Channel.EMAIL: Channel.TEAMS},
    )

    result = await router.send(
        notification,
        criticality="CRITICAL",
    )

    assert primary.send.await_count == 1
    assert secondary.send.await_count == 1
    assert result.channel == Channel.TEAMS
    assert result.attempts == 2
    assert result.delivery_status == DeliveryStatus.FALLBACK_SENT
    assert result.sent_at is not None


@pytest.mark.asyncio
async def test_fallback_echoue(notification):
    primary = AsyncMock(spec=NotificationChannel)
    primary.send.return_value = False

    secondary = AsyncMock(spec=NotificationChannel)
    secondary.send.return_value = False

    router = NotificationRouter(
        channels={
            Channel.EMAIL: primary,
            Channel.TEAMS: secondary,
        },
        fallback_channels={Channel.EMAIL: Channel.TEAMS},
    )

    result = await router.send(
        notification,
        criticality="CRITICAL",
    )

    assert primary.send.await_count == 1
    assert secondary.send.await_count == 1
    assert result.attempts == 2
    assert result.delivery_status == DeliveryStatus.FAILED

def test_configuration_delais_invalide():
    with pytest.raises(ValueError):
        NotificationRouter(
            channels={},
            retry_delays=(1.0,),
        )

def test_delai_negatif_refuse():
    with pytest.raises(ValueError):
        NotificationRouter(
            channels={},
            retry_delays=(-1.0, 2.0),
        )


def test_delai_booleen_refuse():
    with pytest.raises(ValueError):
        NotificationRouter(
            channels={},
            retry_delays=(True, 2.0),
        )

@pytest.mark.asyncio
async def test_critical_notification_attempts_exhausted(notification):
    primary = AsyncMock(spec=NotificationChannel)
    secondary = AsyncMock(spec=NotificationChannel)

    router = NotificationRouter(
        channels={
            Channel.EMAIL: primary,
            Channel.TEAMS: secondary,
        },
        fallback_channels={
            Channel.EMAIL: Channel.TEAMS,
        },
    )

    exhausted = notification.model_copy(
        update={"attempts": 3},
    )

    result = await router.send(
        exhausted,
        criticality="CRITICAL",
    )

    assert result.delivery_status == DeliveryStatus.FAILED
    assert result.attempts == 3

    primary.send.assert_not_awaited()
    secondary.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_critical_primary_channel_success(notification):
    primary = AsyncMock(spec=NotificationChannel)
    primary.send.return_value = True

    secondary = AsyncMock(spec=NotificationChannel)

    router = NotificationRouter(
        channels={
            Channel.EMAIL: primary,
            Channel.TEAMS: secondary,
        },
        fallback_channels={
            Channel.EMAIL: Channel.TEAMS,
        },
    )

    result = await router.send(
        notification,
        criticality="CRITICAL",
    )

    assert result.delivery_status == DeliveryStatus.SENT
    assert result.channel == Channel.EMAIL
    assert result.attempts == 1
    assert result.sent_at is not None

    primary.send.assert_awaited_once()
    secondary.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_critical_notification_without_fallback(notification):
    primary = AsyncMock(spec=NotificationChannel)
    primary.send.return_value = False

    router = NotificationRouter(
        channels={Channel.EMAIL: primary},
    )

    result = await router.send(
        notification,
        criticality="CRITICAL",
    )

    assert result.delivery_status == DeliveryStatus.FAILED
    assert result.attempts == 1
    assert result.sent_at is None

    primary.send.assert_awaited_once()