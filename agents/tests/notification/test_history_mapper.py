"""Tests de conversion du contrat Notification vers le message F."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agents.notification.history_mapper import build_notification_history
from app.agents.notification.recipient_contracts import Recipient
from app.agents.notification.router import NotificationRouter
from app.contracts.notification import Channel, DeliveryStatus, Notification


def mask_for_test(value: str) -> str:
    """Fonction de masquage fictive réservée aux tests."""

    return value.replace("PRIVATE_TEST_VALUE", "[MASKED]")


@pytest.fixture
def recipient() -> Recipient:
    """Destinataire retourné par le message E."""

    return Recipient(
        user_id=12,
        email="ahmed@exemple.local",
    )


@pytest.fixture
def notification(recipient) -> Notification:
    """Notification interne envoyée avec succès."""

    return Notification(
        incident_id=uuid4(),
        incident_version=1,
        channel=Channel.EMAIL,
        recipients=[recipient.email],
        subject="[HIGH] Incident détecté",
        message="Une anomalie a été détectée.",
        delivery_status=DeliveryStatus.SENT,
        attempts=2,
        sent_at=datetime.now(UTC),
        trace_id=str(uuid4()),
    )


# =========================================================
# 1. Conversion complète du contrat
# =========================================================


def test_maps_notification_to_history(notification, recipient):
    history = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    assert history.schema_version == "1.0"
    assert history.id == notification.notification_id
    assert history.incident_id == notification.incident_id
    assert history.trace_id == notification.trace_id
    assert history.user_id == recipient.user_id
    assert history.recipient == recipient.email

    assert history.channel == "EMAIL"
    assert history.status == "SENT"
    assert history.subject == notification.subject
    assert history.message == notification.message
    assert history.attempts == notification.attempts
    assert history.sent_at == notification.sent_at
    assert history.approval_id is None
    assert history.error is None


# =========================================================
# 2. Conversion des canaux
# =========================================================


@pytest.mark.parametrize(
    ("channel", "expected"),
    [
        (Channel.DASHBOARD, "DASHBOARD"),
        (Channel.EMAIL, "EMAIL"),
        (Channel.TEAMS, "TEAMS"),
    ],
)
def test_channel_mapping(
    notification,
    recipient,
    channel,
    expected,
):
    notification = notification.model_copy(
        update={"channel": channel},
    )

    history = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    assert history.channel == expected


def test_unsupported_channel_is_rejected(notification, recipient):
    # model_copy permet de simuler un état interne invalide.
    invalid = notification.model_copy(
        update={"channel": "SMS"},
    )

    with pytest.raises(ValueError, match="Canal non pris en charge"):
        build_notification_history(
            invalid,
            recipient,
            mask_secrets=mask_for_test,
        )


# =========================================================
# 3. Intégration du fallback réel du routeur
# =========================================================


@pytest.mark.asyncio
async def test_router_fallback_mapping(notification, recipient):
    primary = Mock()
    primary.send = AsyncMock(return_value=False)

    fallback = Mock()
    fallback.send = AsyncMock(return_value=True)

    router = NotificationRouter(
        channels={
            Channel.EMAIL: primary,
            Channel.DASHBOARD: fallback,
        },
        retry_delays=(0.0, 0.0),
        fallback_channels={
            Channel.EMAIL: Channel.DASHBOARD,
        },
    )

    pending = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.PENDING,
            "attempts": 0,
            "sent_at": None,
        },
    )

    result = await router.send(
        pending,
        criticality="CRITICAL",
    )

    history = build_notification_history(
        result,
        recipient,
        mask_secrets=mask_for_test,
    )

    assert history.status == "FALLBACK_SENT"
    assert history.channel == "DASHBOARD"
    assert history.id == notification.notification_id
    assert history.attempts == 2
    assert history.sent_at is not None

    primary.send.assert_awaited_once()
    fallback.send.assert_awaited_once()


# =========================================================
# 4. Gestion des échecs
# =========================================================


def test_failed_notification_mapping(notification, recipient):
    failed = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.FAILED,
            "attempts": 3,
            "sent_at": None,
        },
    )

    history = build_notification_history(
        failed,
        recipient,
        mask_secrets=mask_for_test,
        error="Échec de livraison.",
    )

    assert history.status == "FAILED"
    assert history.attempts == 3
    assert history.error == "Échec de livraison."
    assert history.sent_at is None


def test_failed_without_attempts(notification, recipient):
    failed = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.FAILED,
            "attempts": 0,
            "sent_at": None,
        },
    )

    history = build_notification_history(
        failed,
        recipient,
        mask_secrets=mask_for_test,
        error="Canal non configuré.",
    )

    assert history.status == "FAILED"
    assert history.attempts == 0


def test_failed_without_error_is_rejected(notification, recipient):
    failed = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.FAILED,
            "sent_at": None,
        },
    )

    with pytest.raises(ValueError, match="exige une description"):
        build_notification_history(
            failed,
            recipient,
            mask_secrets=mask_for_test,
        )


def test_failed_with_blank_error_is_rejected(notification, recipient):
    failed = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.FAILED,
            "sent_at": None,
        },
    )

    with pytest.raises(ValidationError):
        build_notification_history(
            failed,
            recipient,
            mask_secrets=mask_for_test,
            error="   ",
        )


# =========================================================
# 5. Rejet des statuts intermédiaires
# =========================================================


@pytest.mark.parametrize(
    "status",
    [
        DeliveryStatus.PENDING,
        DeliveryStatus.RETRYING,
        DeliveryStatus.ACKNOWLEDGED,
        DeliveryStatus.ESCALATED,
    ],
)
def test_non_final_status_is_rejected(
    notification,
    recipient,
    status,
):
    notification = notification.model_copy(
        update={"delivery_status": status},
    )

    with pytest.raises(ValueError, match="Seul un statut final"):
        build_notification_history(
            notification,
            recipient,
            mask_secrets=mask_for_test,
        )


# =========================================================
# 6. Validation du destinataire
# =========================================================


def test_multiple_recipients_are_rejected(notification, recipient):
    notification = notification.model_copy(
        update={
            "recipients": [
                recipient.email,
                "other@exemple.local",
            ],
        },
    )

    with pytest.raises(ValueError, match="un seul destinataire"):
        build_notification_history(
            notification,
            recipient,
            mask_secrets=mask_for_test,
        )


def test_empty_recipients_are_rejected(notification, recipient):
    notification = notification.model_copy(
        update={"recipients": []},
    )

    with pytest.raises(ValueError, match="un seul destinataire"):
        build_notification_history(
            notification,
            recipient,
            mask_secrets=mask_for_test,
        )


def test_recipient_mismatch_is_rejected(notification):
    another_recipient = Recipient(
        user_id=13,
        email="other@exemple.local",
    )

    with pytest.raises(ValueError, match="profil Laravel"):
        build_notification_history(
            notification,
            another_recipient,
            mask_secrets=mask_for_test,
        )


# =========================================================
# 7. Approbation humaine et validation finale
# =========================================================


def test_approval_id_is_preserved(notification, recipient):
    approval_id = uuid4()

    history = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
        approval_id=approval_id,
    )

    assert history.approval_id == approval_id


def test_missing_sent_at_is_rejected(notification, recipient):
    notification = notification.model_copy(
        update={"sent_at": None},
    )

    with pytest.raises(ValidationError):
        build_notification_history(
            notification,
            recipient,
            mask_secrets=mask_for_test,
        )


# =========================================================
# 8. Application du masquage
# =========================================================


def test_sensitive_fields_are_masked(notification, recipient):
    notification = notification.model_copy(
        update={
            "delivery_status": DeliveryStatus.FAILED,
            "sent_at": None,
            "subject": "Incident PRIVATE_TEST_VALUE",
            "message": "Détail PRIVATE_TEST_VALUE",
        },
    )

    history = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
        error="Erreur PRIVATE_TEST_VALUE",
    )

    assert history.subject == "Incident [MASKED]"
    assert history.message == "Détail [MASKED]"
    assert history.error == "Erreur [MASKED]"

    assert "PRIVATE_TEST_VALUE" not in history.model_dump_json()


# =========================================================
# 9. Idempotence et non-modification
# =========================================================


def test_mapping_preserves_id_and_content(notification, recipient):
    first = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    second = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    assert first.id == second.id
    assert first.model_dump_json() == second.model_dump_json()


def test_original_notification_is_not_modified(
    notification,
    recipient,
):
    original = notification.model_dump()

    build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    assert notification.model_dump() == original


def test_individual_notifications_have_distinct_ids(
    notification,
    recipient,
):
    second_recipient = Recipient(
        user_id=13,
        email="other@exemple.local",
    )

    second_notification = notification.model_copy(
        update={
            "notification_id": uuid4(),
            "recipients": [second_recipient.email],
        },
    )

    first = build_notification_history(
        notification,
        recipient,
        mask_secrets=mask_for_test,
    )

    second = build_notification_history(
        second_notification,
        second_recipient,
        mask_secrets=mask_for_test,
    )

    assert first.id != second.id
    assert first.user_id != second.user_id
    assert first.incident_id == second.incident_id