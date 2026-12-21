"""LLMService : la façade de l'analyse par le LLM.

Le nœud du graphe n'appelle qu'une méthode, ``analyser``. Derrière : le dossier masqué,
les messages, la boucle d'outils, la conclusion en JSON et la vérification par le code.
Une erreur du fournisseur (réseau, délai, quota) ne remonte jamais : elle devient un code
d'échec, et le nœud se replie sur les règles.
"""

from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel

from app.actions.models import CatalogueActions
from app.catalogue.models import IncidentType
from app.config import Settings
from app.contracts.analyse import Criticality, CriticalityReason
from app.contracts.event import Event

from ..correlation import Incident
from ..rag.recherche import Passage, ResultatRecherche, StatutRecherche
from .boucle import boucle_outils
from .conclusion import conclure
from .documentation import Documentation, RechercheEnCours, creer_documentation, outil_recherche
from .dossier import Dossier, construire_dossier
from .fournisseurs import creer_modele, nom_modele
from .outils import LecteurDonnees, outils_de_lecture
from .prompt import construire_messages, identifiant_passage
from .schema import schema_pour
from .suivi import noter_recherche
from .verification import DiagnosticVerifie, verifier_diagnostic

ECHEC_FOURNISSEUR = "erreur_fournisseur"


@dataclass(frozen=True)
class ResultatLLM:
    """Ce que l'analyse par le LLM a donné, et ce qu'elle a coûté."""

    diagnostic: DiagnosticVerifie | None  # None : échec, voir le code
    tentatives: int
    echec: str | None  # code court, jamais un message d'erreur (il peut contenir des données)
    lectures: int
    limite_atteinte: bool
    recherche: ResultatRecherche | None = None  # recherche automatique ; None : sans RAG
    passages_fournis: tuple[Passage, ...] = ()  # D1..Dn : automatique puis outil
    recherches_outil: int = 0


class LLMService:
    """Configuré une fois au démarrage, puis appelé par le nœud pour chaque incident."""

    def __init__(
        self,
        modele: BaseChatModel,
        catalogue: CatalogueActions,
        lecteur: LecteurDonnees,
        cibles_connues: frozenset[str],
        max_tours: int,
        *,
        fournisseur: str,
        nom_modele: str,
        seuil: float,
        documentation: Documentation | None = None,
        outil_recherche: bool = True,
        rag_actif: bool = False,
    ) -> None:
        self.modele = modele
        self.catalogue = catalogue
        self.lecteur = lecteur
        self.cibles_connues = cibles_connues
        self.max_tours = max_tours
        self.fournisseur = fournisseur  # pour llm_meta de l'analyse
        self.nom_modele = nom_modele  # pour llm_meta de l'analyse
        self.seuil = seuil  # confiance minimale sans revue humaine
        self.documentation = documentation  # None : analyse sans RAG
        self.rag_actif = rag_actif  # RAG demandé par la configuration (même s'il n'a pas chargé)
        self.outil_recherche = outil_recherche  # le LLM peut-il chercher lui-même ?

    def analyser(
        self,
        evenement: Event,
        incident: Incident,
        type_incident: IncidentType,
        criticite: Criticality,
        raisons: tuple[CriticalityReason, ...],
    ) -> ResultatLLM:
        """Dossier → messages → outils → conclusion → vérification."""
        dossier = construire_dossier(evenement, type_incident, criticite, raisons, incident)
        recherche = self._chercher(dossier)
        if recherche is not None:
            noter_recherche(recherche, type_incident, evenement, incident.id)
        passages = recherche.passages if recherche else ()
        messages = construire_messages(dossier, self.catalogue, passages)
        en_cours = self._recherche_en_cours(recherche, passages, type_incident)
        outils = outils_de_lecture(self.catalogue, type_incident)
        if en_cours is not None:
            outils.append(outil_recherche())
        try:
            boucle = boucle_outils(
                self.modele, messages, outils, self.lecteur, evenement, self.max_tours, en_cours
            )
            fournis = tuple(en_cours.passages) if en_cours else tuple(passages)
            sources = [identifiant_passage(rang) for rang in range(1, len(fournis) + 1)]
            conclusion = conclure(
                self.modele, boucle.messages, schema_pour(self.catalogue, type_incident, sources)
            )
        except Exception:  # réseau, délai, quota... : on ne garde jamais le message d'erreur
            return ResultatLLM(None, 1, ECHEC_FOURNISSEUR, 0, False, recherche, passages)

        if conclusion.diagnostic is None:
            return ResultatLLM(
                None,
                conclusion.tentatives,
                conclusion.echec,
                boucle.appels,
                boucle.limite_atteinte,
                recherche,
                fournis,
                boucle.recherches,
            )

        # Les preuves doivent venir des faits de cet incident : le dossier (dernier message)
        # et les outils. Jamais de la documentation : elle décrit le cas général.
        texte_source = "\n".join([str(messages[-1].content), *boucle.donnees])
        verifie = verifier_diagnostic(
            conclusion.diagnostic,
            texte_source,
            self.catalogue,
            self.cibles_connues,
            evenement.component,
            type_incident,
            frozenset(sources),
        )
        return ResultatLLM(
            verifie,
            conclusion.tentatives,
            None,
            boucle.appels,
            boucle.limite_atteinte,
            recherche,
            fournis,
            boucle.recherches,
        )

    def _chercher(self, dossier: Dossier) -> ResultatRecherche | None:
        """None : RAG désactivé. Demandé mais pas chargé au démarrage : indisponible."""
        if self.documentation is not None:
            return self.documentation.chercher(dossier)
        if self.rag_actif:
            return ResultatRecherche(StatutRecherche.DOCUMENTATION_INDISPONIBLE)
        return None

    def _recherche_en_cours(
        self,
        recherche: ResultatRecherche | None,
        passages: tuple[Passage, ...],
        type_incident: IncidentType,
    ) -> RechercheEnCours | None:
        """L'outil de recherche n'est proposé que s'il peut servir (RAG disponible, réglage)."""
        if (
            self.documentation is None
            or not self.outil_recherche
            or recherche is None
            or recherche.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE
        ):
            return None
        return RechercheEnCours(
            self.documentation, type_incident, self.max_tours, passages=list(passages)
        )


def creer_service(
    config: Settings,
    catalogue: CatalogueActions,
    cibles_connues: frozenset[str],
    lecteur: LecteurDonnees,
) -> LLMService:
    """Le service tel que la configuration le décrit (au démarrage du worker)."""
    return LLMService(
        creer_modele(config),
        catalogue,
        lecteur,
        cibles_connues,
        config.llm_max_tours,
        fournisseur=config.llm_provider,
        nom_modele=nom_modele(config),
        seuil=config.llm_confidence_threshold,
        documentation=creer_documentation(config),
        outil_recherche=config.rag_outil_actif,
        rag_actif=config.rag_active,
    )
