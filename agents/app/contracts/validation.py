"""Validation sûre  des contrats (Event reçu, Analyse produite) (données non fiables).

Une erreur Pydantic recopie la valeur fautive (« input_value=... »). Un message
d'événement peut contenir un secret mal masqué : l'erreur levée ici ne garde que
le champ, le type d'erreur et une explication, jamais la valeur reçue.
"""

from typing import Any

from pydantic import ValidationError

from .analyse import Analyse
from .event import Event

CHAMP_COHERENCE = "(coherence)"


class EvenementInvalide(ValueError):
    """Événement refusé par le contrat. Ne contient jamais la valeur reçue."""

    def __init__(self, erreurs: list[dict[str, str]]) -> None:
        self.erreurs = erreurs
        champs = ", ".join(erreur["champ"] for erreur in erreurs)
        super().__init__(f"Événement invalide ({len(erreurs)} erreur(s)) : {champs}")


class AnalyseInvalide(ValueError):
    """Analyse refusée par le contrat. Ne contient jamais la valeur reçue."""

    def __init__(self, erreurs: list[dict[str, str]]) -> None:
        self.erreurs = erreurs
        champs = ", ".join(erreur["champ"] for erreur in erreurs)
        super().__init__(f"Analyse invalide ({len(erreurs)} erreur(s)) : {champs}")


def erreurs_sans_valeur(erreur: ValidationError) -> list[dict[str, str]]:
    """Champ, type et explication de chaque erreur, sans la valeur reçue."""
    details = erreur.errors(include_input=False, include_url=False, include_context=False)
    return [
        {
            "champ": ".".join(str(partie) for partie in detail["loc"]) or CHAMP_COHERENCE,
            "type": detail["type"],
            "message": detail["msg"],
        }
        for detail in details
    ]


def valider_evenement(donnees: dict[str, Any]) -> Event:
    """Valide un événement reçu, ou lève EvenementInvalide sans fuite de données."""
    try:
        return Event.model_validate(donnees)
    except ValidationError as erreur:
        raise EvenementInvalide(erreurs_sans_valeur(erreur)) from None


def valider_analyse(donnees: dict[str, Any]) -> Analyse:
    """Valide une analyse construite par l'Agent 2, ou lève AnalyseInvalide sans fuite."""
    try:
        return Analyse.model_validate(donnees)
    except ValidationError as erreur:
        raise AnalyseInvalide(erreurs_sans_valeur(erreur)) from None
