"""Adaptateur du contrat Notification vers le message F Laravel."""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from app.agents.notification.history_contracts import NotificationHistory
from app.agents.notification.recipient_contracts import Recipient
from app.contracts.notification import Channel, DeliveryStatus, Notification

_HISTORY_CHANNELS: dict[
    Channel,
    Literal["DASHBOARD", "EMAIL", "TEAMS"],
] = {
    Channel.DASHBOARD: "DASHBOARD",
    Channel.EMAIL: "EMAIL",
    Channel.TEAMS: "TEAMS",
}


_HISTORY_STATUSES: dict[
    DeliveryStatus,
    Literal["SENT", "FALLBACK_SENT", "FAILED"],
] = {
    DeliveryStatus.SENT: "SENT",
    DeliveryStatus.FALLBACK_SENT: "FALLBACK_SENT",
    DeliveryStatus.FAILED: "FAILED",
}


def build_notification_history(
    notification: Notification,
    recipient: Recipient,
    *,
    mask_secrets: Callable[[str], str],
    approval_id: UUID | None = None,
    error: str | None = None,
) -> NotificationHistory:
    """Convertit un résultat individuel en message F."""

    status = _HISTORY_STATUSES.get(
        notification.delivery_status
    )

    if status is None:
        raise ValueError(
            "Seul un statut final peut être historisé."
        )

    channel = _HISTORY_CHANNELS.get(notification.channel)

    if channel is None:
        raise ValueError(
            "Canal non pris en charge par Laravel."
        )

    if len(notification.recipients) != 1:
        raise ValueError(
            "Le message F exige un seul destinataire."
        )

    if notification.recipients[0] != recipient.email:
        raise ValueError(
            "Le destinataire ne correspond pas au profil Laravel."
        )

    if status == "FAILED" and error is None:
        raise ValueError(
            "Un résultat FAILED exige une description d'erreur."
        )

    return NotificationHistory(
        id=notification.notification_id,
        trace_id=notification.trace_id,
        incident_id=notification.incident_id,
        approval_id=approval_id,
        user_id=recipient.user_id,
        channel=channel,
        recipient=recipient.email,
        subject=mask_secrets(notification.subject),
        message=mask_secrets(notification.message),
        status=status,
        attempts=notification.attempts,
        error=(
            mask_secrets(error)
            if error is not None
            else None
        ),
        sent_at=notification.sent_at,
    )
