"""Suivi de la recherche documentaire : combien de recherches, et lesquelles n'ont rien trouvé.

Deux traces, chacune avec son rôle :
- un compteur Prometheus par type d'incident et par statut, pour voir les tendances (taux
  de lacunes, pannes du RAG). Labels volontairement peu nombreux : jamais le composant ni
  l'incident en label (trop de valeurs différentes ralentissent Prometheus) ;
- une ligne de journal par lacune documentaire, pour retrouver les cas précis. Elle donne
  l'incident, jamais la question : le message reste là où il est protégé.
Seule la recherche automatique est comptée : elle part de l'incident lui-même. Une recherche
de l'outil peut viser à côté sans que ce soit un manque de fiche.
"""

import logging
from uuid import UUID

from prometheus_client import Counter

from app.catalogue.models import IncidentType
from app.contracts.event import Event

from ..rag.recherche import ResultatRecherche, StatutRecherche

journal = logging.getLogger(__name__)

RECHERCHES = Counter(
    "intelliops_rag_recherches",
    "Recherches documentaires automatiques, par type d'incident et par statut.",
    ["type_incident", "statut"],
)
# Toutes les combinaisons existent dès le démarrage, à 0 : un tableau de bord voit « 0 lacune »
# au lieu de « aucune donnée ».
for _type in IncidentType:
    for _statut in StatutRecherche:
        RECHERCHES.labels(type_incident=_type.value, statut=_statut.value)


def noter_recherche(
    recherche: ResultatRecherche,
    type_incident: IncidentType,
    evenement: Event,
    incident_id: UUID,
) -> None:
    """Compte la recherche ; une lacune documentaire laisse aussi une ligne de journal."""
    RECHERCHES.labels(type_incident=type_incident.value, statut=recherche.statut.value).inc()
    if recherche.statut is StatutRecherche.AUCUN_PASSAGE_PERTINENT:
        journal.info(
            "lacune documentaire : incident %s, type %s, composant %s, source %s",
            incident_id,
            type_incident.value,
            evenement.component,
            evenement.source.value,
        )
