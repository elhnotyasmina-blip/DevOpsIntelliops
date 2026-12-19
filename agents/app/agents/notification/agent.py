# notify(incident) -> list[Notification]

"""Point d'entrée de l'Agent 3 Notification."""

from typing import Any

from app.contracts.analyse import Analyse
from app.contracts.validation import valider_analyse


def recevoir_analyse(donnees: dict[str, Any]) -> Analyse:
    """Valide les données reçues de l'Agent 2.

    Retourne le contrat Analyse officiel si les données sont valides.
    Lève AnalyseInvalide dans le cas contraire.
    """
    return valider_analyse(donnees)
