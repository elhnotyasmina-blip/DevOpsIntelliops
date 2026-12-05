# sévérité → canaux + destinataires

"""Routeur des notifications de l'Agent 3."""

import asyncio
import logging
from datetime import UTC, datetime

from app.contracts.notification import (
    Channel,
    DeliveryStatus,
    Notification,
)
from app.agents.notification.channels.base import NotificationChannel

logger = logging.getLogger(__name__)


class NotificationRouter:
    """Dirige les notifications vers le canal approprié."""

    def __init__(
        self,
        channels: dict[Channel, NotificationChannel],
        retry_delays: tuple[float, float] = (1.0, 2.0),
    ) -> None:
        self.channels = channels
        self.retry_delays = retry_delays

    async def send(
        self,
        notification: Notification,
    ) -> Notification:
        """Envoie une notification avec trois tentatives maximum."""

        channel = self.channels.get(notification.channel)

        if channel is None:
            logger.error(
                "Canal non configuré : %s",
                notification.channel,
            )
            return notification.model_copy(
                update={"delivery_status": DeliveryStatus.FAILED}
            )

        attempts = notification.attempts

        for attempt in range(attempts, 3):
            current = notification.model_copy(
                update={
                    "attempts": attempt + 1,
                    "delivery_status": (
                        DeliveryStatus.PENDING
                        if attempt == 0
                        else DeliveryStatus.RETRYING
                    ),
                }
            )

            try:
                success = await channel.send(current)
            except Exception:
                logger.exception(
                    "Erreur pendant l'envoi de la notification %s",
                    notification.notification_id,
                )
                success = False

            if success:
                return current.model_copy(
                    update={
                        "delivery_status": DeliveryStatus.SENT,
                        "sent_at": datetime.now(UTC),
                    }
                )

            logger.warning(
                "Échec de la tentative %s pour la notification %s",
                attempt + 1,
                notification.notification_id,
            )

            if attempt < 2:
                await asyncio.sleep(self.retry_delays[attempt])

        return notification.model_copy(
            update={
                "attempts": 3,
                "delivery_status": DeliveryStatus.FAILED,
            }
        )
