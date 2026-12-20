"""Tests de la boucle d'outils, avec un faux LLM (aucun appel réseau)."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.actions.models import CatalogueActions
from app.agents.analysis.llm.boucle import DEJA_FOURNI, OUTIL_INCONNU, boucle_outils
from app.agents.analysis.llm.documentation import RechercheEnCours, outil_recherche
from app.agents.analysis.llm.outils import LecteurSimule, outils_de_lecture
from app.catalogue.models import IncidentType
from app.contracts.event import Event

from .faux_llm import demande_outil, faux_modele

DEPART = [SystemMessage("règles"), HumanMessage("<incident>...</incident>")]
LOGS = "psycopg.OperationalError: connection refused localhost:5432"
FAUX_JETON = "glpat-" + "x" * 20  # construit à l'exécution (gitleaks)


@pytest.fixture
def outils(catalogue_actions: CatalogueActions) -> list[dict[str, Any]]:
    return outils_de_lecture(catalogue_actions, IncidentType.PIPELINE)  # get_job_logs


def test_un_appel_puis_pret(outils: list[dict[str, Any]], evenement: Event) -> None:
    modele = faux_modele(demande_outil("get_job_logs"), AIMessage("PRÊT"))
    lecteur = LecteurSimule({"get_job_logs": LOGS})

    resultat = boucle_outils(modele, DEPART, outils, lecteur, evenement, max_tours=3)

    assert [m.type for m in resultat.messages] == ["system", "human", "ai", "tool"]
    assert LOGS in resultat.messages[-1].content
    assert resultat.appels == 1
    assert len(resultat.donnees) == 1
    assert resultat.limite_atteinte is False


def test_un_outil_non_permis_n_est_jamais_execute(
    outils: list[dict[str, Any]], evenement: Event
) -> None:
    modele = faux_modele(demande_outil("retrigger_pipeline"), AIMessage("PRÊT"))
    lecteur = LecteurSimule({"retrigger_pipeline": "ne doit jamais être lu"})

    resultat = boucle_outils(modele, DEPART, outils, lecteur, evenement, max_tours=3)

    assert isinstance(resultat.messages[-1], ToolMessage)
    assert resultat.messages[-1].content == OUTIL_INCONNU
    assert resultat.appels == 0


def test_un_outil_redemande_n_est_pas_relu(outils: list[dict[str, Any]], evenement: Event) -> None:
    modele = faux_modele(
        demande_outil("get_job_logs"), demande_outil("get_job_logs"), AIMessage("PRÊT")
    )

    resultat = boucle_outils(modele, DEPART, outils, LecteurSimule(), evenement, max_tours=3)

    assert resultat.messages[-1].content == DEJA_FOURNI
    assert resultat.appels == 1


def test_la_limite_de_tours_arrete_la_boucle(
    outils: list[dict[str, Any]], evenement: Event
) -> None:
    modele = faux_modele(demande_outil("get_job_logs"), demande_outil("get_job_logs"))

    resultat = boucle_outils(modele, DEPART, outils, LecteurSimule(), evenement, max_tours=2)

    assert resultat.limite_atteinte is True


def test_sans_outil_le_modele_n_est_pas_appele(evenement: Event) -> None:
    modele = faux_modele()  # aucune réponse prévue : un appel ferait échouer le test

    resultat = boucle_outils(modele, DEPART, [], LecteurSimule(), evenement, max_tours=3)

    assert resultat.messages == DEPART
    assert resultat.appels == 0


def test_le_resultat_d_un_outil_est_masque(outils: list[dict[str, Any]], evenement: Event) -> None:
    modele = faux_modele(demande_outil("get_job_logs"), AIMessage("PRÊT"))
    lecteur = LecteurSimule({"get_job_logs": f"token {FAUX_JETON}"})

    resultat = boucle_outils(modele, DEPART, outils, lecteur, evenement, max_tours=3)

    assert FAUX_JETON not in resultat.messages[-1].content


# ---------------------------------------------------------------- outil de recherche


class FausseRecherche(RechercheEnCours):
    """Rend un bloc de documentation fixe, sans Qdrant."""

    def __init__(self) -> None:
        self.recherches = 0
        self.questions: list[str] = []

    def executer(self, arguments: Any) -> str:
        self.recherches += 1
        self.questions.append(arguments["question"])
        return "<documentation>\n[D1] fiche v1 · Causes\nThe limit is too low.\n</documentation>"


def demande_recherche(question: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": "rechercher_documentation", "args": {"question": question}, "id": "r-0"}
        ],
    )


def test_la_documentation_trouvee_n_est_jamais_une_donnee_de_l_incident(
    outils: list[dict[str, Any]], evenement: Event
) -> None:
    """Les logs lus vont dans donnees (preuves possibles) ; la documentation, jamais."""
    recherche = FausseRecherche()
    modele = faux_modele(
        demande_outil("get_job_logs"), demande_recherche("memory limit"), AIMessage("PRÊT")
    )

    resultat = boucle_outils(
        modele,
        DEPART,
        [*outils, outil_recherche()],
        LecteurSimule({"get_job_logs": LOGS}),
        evenement,
        max_tours=3,
        recherche=recherche,
    )

    assert recherche.questions == ["memory limit"]
    assert resultat.recherches == 1
    assert resultat.appels == 1  # la lecture des logs seulement
    assert len(resultat.donnees) == 1 and LOGS in resultat.donnees[0]
    assert "<documentation>" in str(resultat.messages[-1].content)


def test_outil_de_recherche_sans_recherche_en_cours_refuse(evenement: Event) -> None:
    modele = faux_modele(demande_recherche("memory"), AIMessage("PRÊT"))

    resultat = boucle_outils(
        modele, DEPART, [outil_recherche()], LecteurSimule(), evenement, max_tours=3
    )

    assert resultat.messages[-1].content == OUTIL_INCONNU
    assert resultat.recherches == 0
