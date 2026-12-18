"""Commande d'indexation du RAG : python -m app.agents.analysis.rag.indexer

Lancée une fois au démarrage (service ponctuel, comme une migration de base).
Enchaîne : fiches → modèles → Qdrant → publication (collection versionnée + alias).
Sans effet si ni les fiches ni le modèle n'ont changé.
Code de sortie : 0 si l'index est prêt, 1 sinon. Un échec ne bloque pas l'analyse
par règles : la recherche RAG signalera « documentation indisponible ».
"""

import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path

from qdrant_client import QdrantClient

from app.actions.chargement import charger_actions
from app.config import Settings

from .encodeurs import EncodageInvalide, Encodeur, ModeleNonSupporte, creer_encodeur
from .fiches import FicheInvalide, charger_fiches
from .index import IndexationInvalide, publier_index

journal = logging.getLogger(__name__)

# Nos erreurs ont des messages sûrs (aucun secret) : on peut les afficher en entier.
ERREURS_CONNUES = (FicheInvalide, ModeleNonSupporte, EncodageInvalide, IndexationInvalide)


class QdrantIndisponible(Exception):
    """Qdrant ne répond pas après plusieurs essais."""


def attendre_qdrant(
    client: QdrantClient,
    essais: int = 10,
    pause_s: float = 2.0,
    dormir: Callable[[float], None] = time.sleep,
) -> None:
    """Qdrant peut démarrer après nous : on réessaie quelques fois avant d'abandonner."""
    for essai in range(1, essais + 1):
        try:
            client.get_collections()
            return
        except Exception:  # connexion refusée, délai dépassé... : le détail peut contenir l'URL
            if essai == essais:
                raise QdrantIndisponible(f"Qdrant injoignable après {essais} essais") from None
            dormir(pause_s)


def creer_client(settings: Settings) -> QdrantClient:
    cle = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else ""
    return QdrantClient(url=settings.qdrant_url, api_key=cle or None)


def main(
    settings: Settings | None = None,
    fabrique_encodeur: Callable[[str], Encodeur] = creer_encodeur,
    fabrique_client: Callable[[Settings], QdrantClient] = creer_client,
    attendre: Callable[[QdrantClient], None] = attendre_qdrant,
) -> int:
    """Les fabriques sont remplaçables : les tests passent des faux (aucun modèle, aucun réseau)."""
    settings = settings or Settings()
    try:
        # Les fiches d'abord : une fiche invalide est signalée avant de charger 1 Go de modèle.
        fiches = charger_fiches(Path(settings.rag_knowledge_dir), charger_actions())
        encodeur = fabrique_encodeur(settings.rag_embedding_model)
        client = fabrique_client(settings)
        attendre(client)
        publication = publier_index(client, fiches, encodeur, settings.rag_collection)
    except (*ERREURS_CONNUES, QdrantIndisponible) as erreur:
        journal.error("indexation RAG échouée : %s", erreur)
        return 1
    except Exception as erreur:  # message inconnu : il pourrait contenir un secret
        journal.error("indexation RAG échouée : erreur inattendue (%s)", type(erreur).__name__)
        return 1

    etat = "créée" if publication.creee else "inchangée"
    journal.info(
        "index RAG prêt : collection %s %s, %d morceaux, alias %s",
        publication.collection,
        etat,
        publication.nombre_points,
        settings.rag_collection,
    )
    return 0


if __name__ == "__main__":
    reglages = Settings()
    logging.basicConfig(
        level=reglages.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # une ligne par requête HTTP : trop bavard
    sys.exit(main(reglages))
