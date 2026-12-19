"""Le lien entre le RAG et le LLM : la question de recherche et l'accès à la documentation.

La question part du dossier, déjà masqué : jamais de l'événement brut.
L'encodeur et le client Qdrant sont préparés une fois, au démarrage du worker.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.config import Settings

from ..rag.encodeurs import Encodeur, ModeleNonSupporte, creer_encodeur
from ..rag.indexer import creer_client
from ..rag.recherche import ClientRecherche, ResultatRecherche, rechercher
from .dossier import Dossier

journal = logging.getLogger(__name__)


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
        return rechercher(
            self.client,
            self.encodeur,
            self.alias,
            question_recherche(dossier),
            type_incident=dossier.type_incident,
            top_k=self.top_k,
            seuil=self.seuil,
        )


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
