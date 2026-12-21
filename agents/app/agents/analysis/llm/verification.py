"""Vérifier la réponse du LLM avant d'en faire une analyse.

Le JSON valide ne prouve rien sur le fond : ici, le code contrôle chaque champ et
calcule lui-même la confiance. Les anomalies sont des codes courts, jamais le texte
du LLM (donnée non fiable, qui pourrait contenir n'importe quoi).
"""

import re
from dataclasses import dataclass

from app.actions.construction import ActionRefusee, construire_action
from app.actions.models import CatalogueActions
from app.catalogue.models import IncidentType
from app.contracts.analyse import RecommendedAction

from .schema import AUCUNE_ACTION, DiagnosticLLM

MAX_PREUVES = 3
MIN_LONGUEUR_PREUVE = 10  # « error » serait présent partout : une preuve doit être précise
MAX_LONGUEUR_CAUSE = 1000  # limite du champ probable_cause du contrat Analyse
MAX_LONGUEUR_LACUNE = 200

# Confiance calculée par le code (jamais demandée au modèle). Valeurs de départ, à calibrer
# sur le banc d'évaluation.
CONFIANCE_CAUSE = 0.5
BONUS_PAR_PREUVE = 0.15
PENALITE_PREUVE_ABSENTE = 0.2
PENALITE_ACTION_REFUSEE = 0.2
# Analyse inachevée (limite de tours) : une cause sans bonus de preuves
PLAFOND_INCOMPLETE = CONFIANCE_CAUSE


@dataclass(frozen=True)
class DiagnosticVerifie:
    """Ce qui reste de la réponse du LLM une fois contrôlée par le code."""

    cause: str | None
    preuves: tuple[str, ...]
    action: RecommendedAction | None
    lacune: str | None
    confiance: float
    anomalies: tuple[str, ...]
    sources: tuple[str, ...] = ()  # identifiants des passages cités, tous réellement fournis


def _normaliser(texte: str) -> str:
    """Espaces et retours à la ligne ramenés à un seul espace (le modèle les recopie mal)."""
    return re.sub(r"\s+", " ", texte).strip()


def verifier_diagnostic(
    diagnostic: DiagnosticLLM,
    texte_source: str,
    catalogue: CatalogueActions,
    cibles_connues: frozenset[str],
    cible: str,
    type_incident: IncidentType,
    sources_fournies: frozenset[str] = frozenset(),
) -> DiagnosticVerifie:
    """Contrôle la réponse du LLM contre le texte qui lui a été envoyé et le catalogue."""
    anomalies: list[str] = []

    # 1. La cause : présente, et pas démesurée
    cause = (diagnostic.cause_probable or "").strip() or None
    if cause is not None and len(cause) > MAX_LONGUEUR_CAUSE:
        anomalies.append("cause_trop_longue")
        cause = None

    # 2. Les preuves : recopiées du texte réellement envoyé au modèle, au plus 3
    source = _normaliser(texte_source)
    preuves: list[str] = []
    absentes = 0
    for preuve in diagnostic.preuves:
        extrait = _normaliser(preuve)
        if len(extrait) < MIN_LONGUEUR_PREUVE or extrait not in source:
            absentes += 1
        elif extrait not in preuves:
            preuves.append(extrait)
    if absentes:
        anomalies.append("preuve_absente")
    preuves = preuves[:MAX_PREUVES]

    # 3. L'action : revérifiée par le catalogue (type d'incident, cible, risque, approbation)
    action: RecommendedAction | None = None
    action_refusee = False
    if diagnostic.action_recommandee != AUCUNE_ACTION:
        justification = (diagnostic.justification_action or "").strip()
        try:
            if not justification:
                raise ActionRefusee("justification manquante")
            action = construire_action(
                catalogue,
                cibles_connues,
                diagnostic.action_recommandee,
                cible,
                justification,
                type_incident,
            )
        except ActionRefusee:
            action_refusee = True
            anomalies.append("action_refusee")

    # 4. La lacune : gardée comme simple texte, jamais exécutable
    lacune = (diagnostic.action_hors_catalogue or "").strip()[:MAX_LONGUEUR_LACUNE] or None

    # 5. Les sources : seulement des passages réellement fournis (une citation n'est pas une
    #    preuve : elle ne change pas la confiance)
    sources: list[str] = []
    for source_citee in diagnostic.sources:
        if source_citee not in sources_fournies:
            if "source_inconnue" not in anomalies:
                anomalies.append("source_inconnue")
        elif source_citee not in sources:
            sources.append(source_citee)

    # 6. La confiance, calculée par le code
    confiance = 0.0
    if cause is not None:
        confiance = CONFIANCE_CAUSE + BONUS_PAR_PREUVE * len(preuves)
        confiance -= PENALITE_PREUVE_ABSENTE * absentes
        if action_refusee:
            confiance -= PENALITE_ACTION_REFUSEE
    confiance = round(min(1.0, max(0.0, confiance)), 2)

    return DiagnosticVerifie(
        cause=cause,
        preuves=tuple(preuves),
        action=action,
        lacune=lacune,
        confiance=confiance,
        anomalies=tuple(anomalies),
        sources=tuple(sources),
    )
