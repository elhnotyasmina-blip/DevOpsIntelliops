# interface Notifier

"""Interface commune des canaux de notification."""

from abc import ABC, abstractmethod

from app.contracts.notification import Notification


class NotificationChannel(ABC):
    """Interface que chaque canal de notification doit respecter."""

    @abstractmethod
    async def send(self, notification: Notification) -> bool:
        """
        Envoie une notification.

        Returns:
            True si l'envoi a réussi, False sinon.
        """
        raise NotImplementedError
