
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
        fallback_channels: dict[Channel, Channel] | None = None,
    ) -> None:
        if len(retry_delays) != 2:
            raise ValueError("Deux délais sont nécessaires pour trois tentatives.")

        if any(
            not isinstance(delay, (int, float))
            or isinstance(delay, bool)
            or delay < 0
            for delay in retry_delays
        ):
            raise ValueError("Les délais doivent être des nombres positifs ou nuls.")

        self.channels = channels
        self.retry_delays = retry_delays
        self.fallback_channels = fallback_channels or {}

    async def _attempt(
        self,
        channel: NotificationChannel,
        notification: Notification,
    ) -> bool:
        """Effectue un envoi et transforme les exceptions en échec."""
        try:
            return await channel.send(notification)
        except Exception:
            logger.exception(
                "Erreur pendant l'envoi de la notification %s",
                notification.notification_id,
            )
            return False

    async def send(
        self,
        notification: Notification,
        *,
        criticality: str | None = None,
    ) -> Notification:
        """Envoie une notification avec retry et fallback CRITICAL."""

        primary = self.channels.get(notification.channel)

        # Basculement immédiat pour un incident critique.
        if criticality == "CRITICAL":
            attempts = notification.attempts

            if attempts >= 3:
                return notification.model_copy(
                    update={"delivery_status": DeliveryStatus.FAILED}
                )

            if primary is not None:
                current = notification.model_copy(
                    update={
                        "attempts": attempts + 1,
                        "delivery_status": DeliveryStatus.PENDING,
                    }
                )
                success = await self._attempt(primary, current)

                if success:
                    return current.model_copy(
                        update={
                            "delivery_status": DeliveryStatus.SENT,
                            "sent_at": datetime.now(UTC),
                        }
                    )

                attempts += 1

            fallback_channel = self.fallback_channels.get(
                notification.channel
            )
            fallback = (
                self.channels.get(fallback_channel)
                if fallback_channel is not None
                else None
            )

            if fallback is None or attempts >= 3:
                return notification.model_copy(
                    update={
                        "attempts": attempts,
                        "delivery_status": DeliveryStatus.FAILED,
                    }
                )

            fallback_notification = notification.model_copy(
                update={
                    "channel": fallback_channel,
                    "attempts": attempts + 1,
                    "delivery_status": DeliveryStatus.RETRYING,
                }
            )

            if await self._attempt(fallback, fallback_notification):
                return fallback_notification.model_copy(
                    update={
                        "delivery_status": DeliveryStatus.FALLBACK_SENT,
                        "sent_at": datetime.now(UTC),
                    }
                )

            return fallback_notification.model_copy(
                update={"delivery_status": DeliveryStatus.FAILED}
            )

        # Comportement habituel pour les incidents non critiques.
        if primary is None:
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

            if await self._attempt(primary, current):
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
