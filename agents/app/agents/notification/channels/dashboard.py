"""Canal de notification Dashboard."""

import logging

from app.contracts.notification import Channel, Notification

from .base import NotificationChannel

logger = logging.getLogger(__name__)


class DashboardChannel(NotificationChannel):
    """Canal d'envoi des notifications vers le Dashboard."""

    async def send(self, notification: Notification) -> bool:
        """Publie une notification sur le Dashboard."""

        if notification.channel != Channel.DASHBOARD:
            raise ValueError(
                "Le canal de la notification doit être DASHBOARD."
            )

        try:
            # TODO : remplacer cette simulation par une véritable
            # publication vers le backend ou le système de stockage.
            logger.info(
                "Notification %s publiée sur le Dashboard.",
                notification.notification_id,
            )
            return True

        except Exception:
            logger.exception(
                "Échec de publication de la notification %s sur le Dashboard.",
                notification.notification_id,
            )
            return False