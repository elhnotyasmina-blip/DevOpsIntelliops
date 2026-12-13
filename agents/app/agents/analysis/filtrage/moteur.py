"""Moteur de filtrage de l'Agent 2 : décide RETENU ou ÉCARTÉ, avec la trace."""

from dataclasses import dataclass
from datetime import date

from ....contracts.event import Event
from .models import Conditions, Decision, FichierRegles, Regle

MOTIF_KEV = "Vulnérabilité KEV (exploitée activement), jamais écartée"
MOTIF_DEFAUT = "Aucune règle ne correspond : événement gardé par prudence"


@dataclass(frozen=True)
class ResultatFiltrage:
    """Décision du filtrage et sa justification."""

    decision: Decision
    motif: str
    version_fichier: int
    regle_id: str | None = None
    regle_version: int | None = None


def est_kev(evenement: Event) -> bool:
    """Vrai seulement si l'Agent 1 a mis le booléen True (pas le texte "true")."""
    return evenement.payload.get("kev") is True


def est_active(regle: Regle, aujourd_hui: date) -> bool:
    """Une règle sans date n'expire pas ; sinon elle vaut jusqu'à expire_le inclus."""
    return regle.expire_le is None or aujourd_hui <= regle.expire_le


def correspond(conditions: Conditions, evenement: Event) -> bool:
    """Vrai si toutes les conditions renseignées correspondent (ET logique)."""
    paires = (
        (conditions.source, evenement.source),
        (conditions.event_type, evenement.event_type),
        (conditions.severity, evenement.severity),
        (conditions.environment, evenement.environment),
        (conditions.component, evenement.component),
    )
    for attendu, recu in paires:
        if attendu is not None and attendu != recu:
            return False
    texte = conditions.message_contient
    return texte is None or texte.lower() in evenement.message.lower()


def filtrer(evenement: Event, fichier: FichierRegles, aujourd_hui: date) -> ResultatFiltrage:
    """KEV d'abord, puis la première règle active qui correspond, sinon RETENU."""
    if est_kev(evenement):
        return ResultatFiltrage(
            decision=Decision.RETENIR, motif=MOTIF_KEV, version_fichier=fichier.version
        )
    for regle in fichier.regles:
        if est_active(regle, aujourd_hui) and correspond(regle.si, evenement):
            return ResultatFiltrage(
                decision=regle.alors,
                motif=regle.motif,
                version_fichier=fichier.version,
                regle_id=regle.id,
                regle_version=regle.version,
            )
    return ResultatFiltrage(
        decision=Decision.RETENIR, motif=MOTIF_DEFAUT, version_fichier=fichier.version
    )
