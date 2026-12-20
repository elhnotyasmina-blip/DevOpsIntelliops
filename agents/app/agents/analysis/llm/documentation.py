"""Le lien entre le RAG et le LLM : la question de recherche et l'accès à la documentation.

Deux façons de chercher :
- la recherche automatique, faite par le code avant le LLM (question tirée du dossier,
  déjà masqué : jamais de l'événement brut) ;
- la recherche agentique : l'outil rechercher_documentation, que le LLM peut appeler pendant
  sa boucle avec sa propre question. Le filtre par type d'incident reste imposé par le code.
L'encodeur et le client Qdrant sont préparés une fois, au démarrage du worker.
"""

import logging
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from app.catalogue.models import IncidentType
from app.config import Settings

from ..rag.encodeurs import Encodeur, ModeleNonSupporte, creer_encodeur
from ..rag.indexer import creer_client
from ..rag.recherche import (
    ClientRecherche,
    Passage,
    ResultatRecherche,
    StatutRecherche,
    rechercher,
)
from .dossier import Dossier
from .prompt import message_documentation

OUTIL_RECHERCHE = "rechercher_documentation"
MAX_LONGUEUR_QUESTION = 300
"""Une question, pas un document : au-delà, le texte est coupé."""

QUESTION_ABSENTE = "ERREUR : la question est vide."
DOCUMENTATION_INDISPONIBLE = "Documentation indisponible pour le moment."
AUCUN_NOUVEAU_PASSAGE = "Aucun nouveau passage pertinent."
LIMITE_RECHERCHES = "Limite de recherches atteinte."

journal = logging.getLogger(__name__)


def _cle(passage: Passage) -> tuple[str, str]:
    """Un passage = une section d'une fiche."""
    return passage.fiche_id, passage.section


def question_recherche(dossier: Dossier) -> str:
    """La source et le message : là où sont les mots que les fiches contiennent.

    Ni le composant (nos fiches sont génériques, elles ne citent pas nos services),
    ni le type d'incident (il sert déjà de filtre), ni la criticité (elle ne dit pas
    quelle documentation chercher).
    """
    source = dossier.source.lower().replace("_", " ")  # LINUX_LOGS → « linux logs »
    message = " ".join(dossier.message.split())  # retours à la ligne et espaces multiples
    return f"{source}: {message}"


@dataclass(frozen=True)
class Documentation:
    """L'accès à la documentation, prêt à servir pour chaque incident."""

    client: ClientRecherche
    encodeur: Encodeur
    alias: str
    top_k: int
    seuil: float

    def chercher(self, dossier: Dossier) -> ResultatRecherche:
        """Recherche automatique : question tirée du dossier, filtre par type d'incident."""
        return self.chercher_question(question_recherche(dossier), dossier.type_incident)

    def chercher_question(
        self,
        question: str,
        type_incident: IncidentType,
        deja_fournis: Collection[tuple[str, str]] = (),
    ) -> ResultatRecherche:
        """Recherche avec une question déjà écrite (par le code ou par le LLM).

        deja_fournis : (fiche, section) déjà donnés au LLM. On en demande d'autant plus à
        Qdrant, puis on les retire : le résultat contient jusqu'à top_k passages nouveaux.
        """
        resultat = rechercher(
            self.client,
            self.encodeur,
            self.alias,
            question,
            type_incident=type_incident,
            top_k=self.top_k + len(deja_fournis),
            seuil=self.seuil,
        )
        if not deja_fournis or resultat.statut is not StatutRecherche.PASSAGES_TROUVES:
            return resultat
        nouveaux = tuple(p for p in resultat.passages if _cle(p) not in deja_fournis)
        if not nouveaux:
            return ResultatRecherche(StatutRecherche.AUCUN_PASSAGE_PERTINENT)
        return replace(resultat, passages=nouveaux[: self.top_k])


def outil_recherche() -> dict[str, Any]:
    """La définition de l'outil (format standard des API) : un seul paramètre, la question."""
    return {
        "type": "function",
        "function": {
            "name": OUTIL_RECHERCHE,
            "description": (
                "Chercher dans les fiches de procédures avec ta propre question, quand tu as"
                " découvert un indice (logs, état) que la documentation fournie ne couvre pas."
                " Rend de nouveaux passages <documentation> : ils orientent, ils ne prouvent rien."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "La question, en anglais (langue des fiches), courte.",
                    }
                },
                "required": ["question"],
            },
        },
    }


@dataclass
class RechercheEnCours:
    """Les passages fournis au LLM pendant une analyse, dans l'ordre : D1, D2, ...

    Créée pour un incident : elle part des passages de la recherche automatique, puis
    ajoute ceux que l'outil trouve. Un passage déjà fourni n'est jamais renvoyé.
    """

    documentation: Documentation
    type_incident: IncidentType  # imposé par le code : le LLM ne choisit pas le filtre
    max_recherches: int
    passages: list[Passage] = field(default_factory=list)
    recherches: int = 0

    def executer(self, arguments: Mapping[str, Any]) -> str:
        """Le contenu renvoyé au LLM pour un appel de l'outil."""
        question = arguments.get("question")
        if not isinstance(question, str) or not question.strip():
            return QUESTION_ABSENTE
        if self.recherches >= self.max_recherches:
            return LIMITE_RECHERCHES
        self.recherches += 1
        resultat = self.documentation.chercher_question(
            question.strip()[:MAX_LONGUEUR_QUESTION],
            self.type_incident,
            {_cle(passage) for passage in self.passages},
        )
        if resultat.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE:
            return DOCUMENTATION_INDISPONIBLE
        nouveaux = list(resultat.passages)
        if not nouveaux:
            return AUCUN_NOUVEAU_PASSAGE
        premier_rang = len(self.passages) + 1
        self.passages.extend(nouveaux)
        return str(message_documentation(nouveaux, premier_rang).content)


def creer_documentation(
    config: Settings,
    fabrique_encodeur: Callable[[str], Encodeur] = creer_encodeur,
    fabrique_client: Callable[[Settings], ClientRecherche] = creer_client,
) -> Documentation | None:
    """Au démarrage. None : le service tourne sans RAG, l'analyse par règles continue.

    Qdrant n'est pas contacté ici (le client se connecte à la première requête) : une panne
    de Qdrant se voit à chaque recherche, et le RAG remarche dès son retour.
    """
    if not config.rag_active:
        journal.info("RAG désactivé par la configuration")
        return None
    try:
        encodeur = fabrique_encodeur(config.rag_embedding_model)
        client = fabrique_client(config)
    except ModeleNonSupporte as erreur:  # notre message : sûr, on l'affiche
        journal.error("RAG indisponible : %s", erreur)
        return None
    except Exception as erreur:  # message inconnu : il pourrait contenir un chemin ou une clé
        journal.error("RAG indisponible : chargement impossible (%s)", type(erreur).__name__)
        return None
    return Documentation(
        client=client,
        encodeur=encodeur,
        alias=config.rag_collection,
        top_k=config.rag_top_k,
        seuil=config.rag_seuil_cosinus,
    )
