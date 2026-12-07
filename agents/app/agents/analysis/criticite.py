"""Criticité par règles : niveau de départ, facteurs explicables, plafond."""

from ...contracts.analyse import Criticality, CriticalityReason
from ...contracts.event import Environment, Event, Severity
from .filtrage.moteur import est_kev

SEUIL_PERSISTANCE = 10
"""Au-delà de ce nombre d'occurrences de la même empreinte, le problème persiste."""

DEPART: dict[Severity, Criticality] = {
    Severity.INFO: Criticality.LOW,
    Severity.LOW: Criticality.LOW,
    Severity.MEDIUM: Criticality.MEDIUM,
    Severity.HIGH: Criticality.HIGH,
    Severity.CRITICAL: Criticality.CRITICAL,
    Severity.UNKNOWN: Criticality.MEDIUM,  # dans le doute, niveau moyen
}
"""Niveau de départ : la gravité d'origine (INFO n'existe pas en criticité)."""

NIVEAUX = list(Criticality)


def calculer_criticite(
    evenement: Event, critique: bool, occurrences: int
) -> tuple[Criticality, tuple[CriticalityReason, ...]]:
    """Criticité et raisons. Rang final = rang de départ + somme des effets."""
    depart = DEPART[evenement.severity]
    raisons: list[CriticalityReason] = []
    if est_kev(evenement):
        effet = Criticality.CRITICAL.rang - depart.rang
        raisons.append(CriticalityReason(factor="kev", effect=effet))
    if evenement.environment is Environment.PRODUCTION:
        raisons.append(CriticalityReason(factor="production", effect=1))
    if critique:
        raisons.append(CriticalityReason(factor="composant_critique", effect=1))
    if occurrences > SEUIL_PERSISTANCE:
        raisons.append(CriticalityReason(factor="persistance", effect=1))

    rang = depart.rang + sum(r.effect for r in raisons)
    if rang > Criticality.CRITICAL.rang:
        raisons.append(CriticalityReason(factor="plafond", effect=Criticality.CRITICAL.rang - rang))
        rang = Criticality.CRITICAL.rang
    return NIVEAUX[rang - 1], tuple(raisons)


def maintenir(
    criticite: Criticality,
    raisons: tuple[CriticalityReason, ...],
    precedente: Criticality | None,
) -> tuple[Criticality, tuple[CriticalityReason, ...]]:
    """Tant que l'incident est ouvert, sa criticité ne redescend pas (raison ajoutée)."""
    if precedente is None or criticite.au_moins(precedente):
        return criticite, raisons
    maintien = CriticalityReason(
        factor="maintien_incident", effect=precedente.rang - criticite.rang
    )
    return precedente, (*raisons, maintien)
