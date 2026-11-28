"""Validation sûre des événements reçus (données non fiables).

Une erreur Pydantic recopie la valeur fautive (« input_value=... »). Un message
d'événement peut contenir un secret mal masqué : l'erreur levée ici ne garde que
le champ, le type d'erreur et une explication, jamais la valeur reçue.
"""

from typing import Any

from pydantic import ValidationError

from .event import Event


class EvenementInvalide(ValueError):
    """Événement refusé par le contrat. Ne contient jamais la valeur reçue."""

    def __init__(self, erreurs: list[dict[str, str]]) -> None:
        self.erreurs = erreurs
        champs = ", ".join(erreur["champ"] for erreur in erreurs)
        super().__init__(f"Événement invalide ({len(erreurs)} erreur(s)) : {champs}")


def valider_evenement(donnees: dict[str, Any]) -> Event:
    """Valide un événement reçu, ou lève EvenementInvalide sans fuite de données."""
    try:
        return Event.model_validate(donnees)
    except ValidationError as erreur:
        details = erreur.errors(include_input=False, include_url=False, include_context=False)
        erreurs = [
            {
                "champ": ".".join(str(partie) for partie in detail["loc"]),
                "type": detail["type"],
                "message": detail["msg"],
            }
            for detail in details
        ]
        raise EvenementInvalide(erreurs) from None