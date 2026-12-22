"""Gestion de l'idempotence des notifications de l'Agent 3."""

from app.contracts.notification import Notification


class NotificationIdempotency:
    """Empêche le traitement répété d'une même notification."""

    def __init__(self) -> None:
        self._processed: set[str] = set()

    def is_duplicate(self, notification: Notification) -> bool:
        """Vérifie si la notification a déjà été traitée."""

        return notification.idempotency_key in self._processed

    def register(self, notification: Notification) -> bool:
        """Enregistre une notification si elle n'existe pas déjà."""

        key = notification.idempotency_key

        if key in self._processed:
            return False

        self._processed.add(key)
        return True
