
"""Tests du contrat Notification de l'Agent 3."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts.notification import (
    Channel,
    DeliveryStatus,
    Notification,
)


@pytest.fixture
def notification_data() -> dict:
    """Données valides pour créer une notification."""

    return {
        "incident_id": uuid4(),
        "incident_version": 1,
        "channel": Channel.EMAIL,
        "recipients": ["admin@intelliops.com"],
        "subject": "Incident critique détecté",
        "message": "Un incident critique a été détecté.",
        "trace_id": "trace-123",
    }


def test_creation_notification_valide(notification_data: dict) -> None:
    """Une notification valide doit être acceptée."""

    notification = Notification(**notification_data)

    assert notification.notification_id is not None
    assert notification.delivery_status == DeliveryStatus.PENDING
    assert notification.attempts == 0
    assert notification.channel == Channel.EMAIL


def test_identifiant_unique(notification_data: dict) -> None:
    """Chaque notification doit avoir un identifiant unique."""

    first = Notification(**notification_data)
    second = Notification(**notification_data)

    assert first.notification_id != second.notification_id


def test_refuser_incident_id_invalide(notification_data: dict) -> None:
    """Un incident_id qui n'est pas un UUID doit être refusé."""

    notification_data["incident_id"] = "incident-invalide"

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_version_invalide(notification_data: dict) -> None:
    """La version doit être supérieure ou égale à 1."""

    notification_data["incident_version"] = 0

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_canal_invalide(notification_data: dict) -> None:
    """Un canal non autorisé doit être refusé."""

    notification_data["channel"] = "whatsapp"

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_liste_destinataires_vide(notification_data: dict) -> None:
    """Une notification doit avoir au moins un destinataire."""

    notification_data["recipients"] = []

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_destinataire_vide(notification_data: dict) -> None:
    """Un destinataire vide doit être refusé."""

    notification_data["recipients"] = ["admin@intelliops.com", "  "]

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_destinataires_dupliques(notification_data: dict) -> None:
    """Les destinataires ne doivent pas être dupliqués."""

    notification_data["recipients"] = [
        "admin@intelliops.com",
        "admin@intelliops.com",
    ]

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_sujet_vide(notification_data: dict) -> None:
    """Le sujet ne doit pas être vide."""

    notification_data["subject"] = "   "

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_message_vide(notification_data: dict) -> None:
    """Le message ne doit pas être vide."""

    notification_data["message"] = ""

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_trace_id_vide(notification_data: dict) -> None:
    """Le trace_id ne doit pas être vide."""

    notification_data["trace_id"] = " "

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_limite_trois_tentatives(notification_data: dict) -> None:
    """Le nombre de tentatives ne doit pas dépasser 3."""

    notification_data["attempts"] = 4

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_accepter_statut_retrying(notification_data: dict) -> None:
    """Le statut RETRYING doit être accepté."""

    notification_data["delivery_status"] = DeliveryStatus.RETRYING

    notification = Notification(**notification_data)

    assert notification.delivery_status == DeliveryStatus.RETRYING


def test_accepter_statut_escalated(notification_data: dict) -> None:
    """Le statut ESCALATED doit être accepté."""

    notification_data["delivery_status"] = DeliveryStatus.ESCALATED

    notification = Notification(**notification_data)

    assert notification.delivery_status == DeliveryStatus.ESCALATED


def test_date_envoi_avec_fuseau_horaire(notification_data: dict) -> None:
    """La date d'envoi doit comporter un fuseau horaire."""

    notification_data["sent_at"] = datetime.now(UTC)

    notification = Notification(**notification_data)

    assert notification.sent_at is not None
    assert notification.sent_at.utcoffset() is not None


def test_refuser_date_sans_fuseau_horaire(notification_data: dict) -> None:
    """Une date sans fuseau horaire doit être refusée."""

    notification_data["sent_at"] = datetime.now()

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_refuser_champ_inconnu(notification_data: dict) -> None:
    """Les champs non définis dans le contrat doivent être refusés."""

    notification_data["unknown_field"] = "valeur"

    with pytest.raises(ValidationError):
        Notification(**notification_data)


def test_notification_immutable(notification_data: dict) -> None:
    """Une notification créée ne doit pas être modifiable."""

    notification = Notification(**notification_data)

    with pytest.raises(ValidationError):
        notification.subject = "Nouveau sujet"


def test_cle_idempotence(notification_data: dict) -> None:
    """Deux notifications identiques doivent avoir la même clé."""

    first = Notification(**notification_data)
    second = Notification(**notification_data)

    assert first.idempotency_key == second.idempotency_key


def test_cle_idempotence_differente_selon_destinataire(
    notification_data: dict,
) -> None:
    """Deux groupes de destinataires différents doivent avoir des clés différentes."""

    first = Notification(**notification_data)

    notification_data["recipients"] = ["responsable@intelliops.com"]
    second = Notification(**notification_data)

    assert first.idempotency_key != second.idempotency_key
