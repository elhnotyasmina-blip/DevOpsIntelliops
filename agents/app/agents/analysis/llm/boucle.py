"""La boucle d'outils : le modèle peut demander des lectures, dans une limite de tours.

Le modèle ne fait que demander ; c'est ce code qui vérifie la demande, lit les données
(par le lecteur), puis renvoie le résultat masqué au modèle. La durée totale est bornée :
au plus max_tours appels, chacun limité par le délai du modèle (llm_timeout_s).

L'outil rechercher_documentation est traité à part : son résultat est de la documentation,
jamais une donnée de l'incident, donc jamais une source de preuves.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from app.contracts.event import Event

from .documentation import OUTIL_RECHERCHE, RechercheEnCours
from .outils import LecteurDonnees, resultat_outil

OUTIL_INCONNU = "ERREUR : outil inconnu ou non permis."
DEJA_FOURNI = "Déjà fourni plus haut dans la conversation."


@dataclass(frozen=True)
class ResultatBoucle:
    """La conversation après les outils, et ce qui a été lu."""

    messages: list[BaseMessage]
    donnees: tuple[str, ...]  # résultats d'outils envoyés au modèle (pour vérifier les preuves)
    appels: int  # lectures réellement faites
    limite_atteinte: bool
    recherches: int = 0  # appels à l'outil de recherche documentaire


def boucle_outils(
    modele: BaseChatModel,
    messages: Sequence[BaseMessage],
    outils: list[dict[str, Any]],
    lecteur: LecteurDonnees,
    evenement: Event,
    max_tours: int,
    recherche: RechercheEnCours | None = None,
) -> ResultatBoucle:
    """Laisse le modèle demander des outils, au plus max_tours fois."""
    conversation = list(messages)
    if not outils:  # aucun outil pour ce type d'incident : rien à demander
        return ResultatBoucle(conversation, (), 0, False)

    def fin(limite: bool) -> ResultatBoucle:
        recherches = recherche.recherches if recherche else 0
        return ResultatBoucle(conversation, tuple(donnees), len(deja_lus), limite, recherches)

    permis = {outil["function"]["name"] for outil in outils}
    avec_outils = modele.bind_tools(outils)
    deja_lus: set[str] = set()
    donnees: list[str] = []

    for _ in range(max_tours):
        reponse = avec_outils.invoke(conversation)
        demandes = reponse.tool_calls if isinstance(reponse, AIMessage) else []
        if not demandes:  # « PRÊT » : on ne garde pas ce texte, il ne sert pas à conclure
            return fin(False)
        conversation.append(reponse)
        for demande in demandes:
            nom = demande["name"]
            if nom not in permis:
                contenu = OUTIL_INCONNU
            elif nom == OUTIL_RECHERCHE and recherche is not None:
                contenu = recherche.executer(demande["args"])  # pas dans donnees : pas une preuve
            elif nom == OUTIL_RECHERCHE:
                contenu = OUTIL_INCONNU
            elif nom in deja_lus:
                contenu = DEJA_FOURNI
            else:
                contenu = resultat_outil(nom, lecteur.lire(nom, evenement))
                deja_lus.add(nom)
                donnees.append(contenu)
            conversation.append(ToolMessage(content=contenu, tool_call_id=demande["id"] or nom))

    return fin(True)
