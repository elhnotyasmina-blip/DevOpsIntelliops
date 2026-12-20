"""Tests de la question de recherche construite à partir du dossier."""

import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from qdrant_client import QdrantClient

from app.actions.chargement import charger_actions
from app.agents.analysis.correlation import Incident
from app.agents.analysis.llm.documentation import (
    AUCUN_NOUVEAU_PASSAGE,
    DOCUMENTATION_INDISPONIBLE,
    LIMITE_RECHERCHES,
    MAX_LONGUEUR_QUESTION,
    OUTIL_RECHERCHE,
    QUESTION_ABSENTE,
    Documentation,
    RechercheEnCours,
    creer_documentation,
    outil_recherche,
    question_recherche,
)
from app.agents.analysis.llm.dossier import Dossier, construire_dossier
from app.agents.analysis.rag.encodeurs import ModeleNonSupporte
from app.agents.analysis.rag.fiches import lire_fiche
from app.agents.analysis.rag.index import publier_index
from app.agents.analysis.rag.recherche import StatutRecherche
from app.catalogue.models import IncidentType
from app.config import Settings
from app.contracts.analyse import Criticality
from app.contracts.event import Environment, Event, Source

from ..rag.faux_encodeur import FauxEncodeur
from ..rag.test_fiches import FICHE

MOMENT = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
def dossier() -> Dossier:
    return Dossier(
        type_incident=IncidentType.INFRASTRUCTURE,
        criticite=Criticality.HIGH,
        raisons_criticite=("production",),
        environnement=Environment.PRODUCTION,
        source=Source.DOCKER,
        composant="payments-worker",
        message="Container OOMKilled, exit code 137, restarting",
        occurrences=3,
        premier_evenement=MOMENT,
        dernier_evenement=MOMENT,
    )


def test_la_question_reprend_la_source_et_le_message(dossier: Dossier) -> None:
    assert question_recherche(dossier) == "docker: Container OOMKilled, exit code 137, restarting"


def test_la_question_ne_contient_que_ce_qui_aide_a_chercher(dossier: Dossier) -> None:
    """Le composant, le type et la criticité dilueraient la question."""
    question = question_recherche(dossier).lower()

    assert "payments-worker" not in question
    assert "infrastructure" not in question
    assert "high" not in question


def test_espaces_et_retours_a_la_ligne_ramenes_a_un_espace(dossier: Dossier) -> None:
    multiligne = replace(dossier, message="OOMKilled\n  exit code 137\t restarting")

    assert question_recherche(multiligne) == "docker: OOMKilled exit code 137 restarting"


def test_source_en_mots(dossier: Dossier) -> None:
    linux = replace(dossier, source=Source.LINUX_LOGS)

    assert question_recherche(linux).startswith("linux logs: ")


def test_un_secret_de_l_evenement_n_arrive_jamais_dans_la_question(evenement: Event) -> None:
    """La question part du dossier masqué, jamais de l'événement brut."""
    faux_jeton = "glpat-" + "x" * 20  # construit à l'exécution (gitleaks)
    piege = evenement.model_copy(update={"message": f"push refused, token {faux_jeton}"})
    incident = Incident(
        id=uuid4(),
        environment=Environment.PRODUCTION,
        composants={"backend"},
        occurrences={"empreinte": 1},
        first_seen=MOMENT,
        last_seen=MOMENT,
    )

    dossier = construire_dossier(piege, IncidentType.PIPELINE, Criticality.HIGH, (), incident)

    assert faux_jeton not in question_recherche(dossier)
    assert "push refused" in question_recherche(dossier)


# ---------------------------------------------------------------- accès à la documentation


def reglages(**valeurs: Any) -> Settings:
    return Settings(_env_file=None, **valeurs)  # type: ignore[call-arg]


def test_creee_avec_les_reglages_de_la_config() -> None:
    noms: list[str] = []

    def fabrique(nom: str) -> FauxEncodeur:
        noms.append(nom)
        return FauxEncodeur()

    documentation = creer_documentation(
        reglages(rag_top_k=3, rag_seuil_cosinus=0.6),
        fabrique_encodeur=fabrique,
        fabrique_client=lambda config: QdrantClient(":memory:"),
    )

    assert documentation is not None
    assert noms == [reglages().rag_embedding_model]
    assert (documentation.alias, documentation.top_k, documentation.seuil) == (
        "intelliops_knowledge",
        3,
        0.6,
    )


def test_desactivee_par_la_config_aucun_modele_charge() -> None:
    def fabrique(nom: str) -> FauxEncodeur:
        raise AssertionError("le modèle ne doit pas être chargé")

    assert creer_documentation(reglages(rag_active=False), fabrique_encodeur=fabrique) is None


def test_modele_non_supporte_message_affiche(caplog: pytest.LogCaptureFixture) -> None:
    def fabrique(nom: str) -> FauxEncodeur:
        raise ModeleNonSupporte(f"modèle d'embedding non supporté : {nom}")

    documentation = creer_documentation(reglages(), fabrique_encodeur=fabrique)

    assert documentation is None
    assert "non supporté" in caplog.text


def test_chargement_impossible_sans_detail_dans_les_journaux(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Le worker démarre quand même ; le message inconnu n'est jamais journalisé."""
    secret = "cle-" + "x" * 12  # construit à l'exécution

    def fabrique(nom: str) -> FauxEncodeur:
        raise OSError(f"/models/{secret}/model.onnx introuvable")

    documentation = creer_documentation(reglages(), fabrique_encodeur=fabrique)

    assert documentation is None
    assert "OSError" in caplog.text
    assert secret not in caplog.text
    assert any(r.levelno == logging.ERROR for r in caplog.records)


@pytest.mark.parametrize("valeurs", [{"rag_top_k": 0}, {"rag_seuil_cosinus": 1.5}])
def test_reglages_invalides_refuses_au_demarrage(valeurs: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        reglages(**valeurs)


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_chercher_depuis_le_dossier(dossier: Dossier) -> None:
    """Bout à bout : dossier → question → recherche filtrée par le type du dossier."""
    client, encodeur = QdrantClient(":memory:"), FauxEncodeur()
    publier_index(client, [lire_fiche(FICHE, charger_actions())], encodeur, "intelliops_knowledge")
    documentation = Documentation(client, encodeur, "intelliops_knowledge", top_k=2, seuil=0.0)

    resultat = documentation.chercher(dossier)

    assert resultat.statut is StatutRecherche.PASSAGES_TROUVES
    assert len(resultat.passages) == 2
    assert encodeur.questions == [question_recherche(dossier)]
    autre_type = documentation.chercher(replace(dossier, type_incident=IncidentType.PIPELINE))
    assert autre_type.statut is StatutRecherche.AUCUN_PASSAGE_PERTINENT


# ---------------------------------------------------------------- outil de recherche


def test_l_outil_a_un_seul_parametre_la_question() -> None:
    fonction = outil_recherche()["function"]

    assert fonction["name"] == OUTIL_RECHERCHE
    assert list(fonction["parameters"]["properties"]) == ["question"]
    assert fonction["parameters"]["required"] == ["question"]


def test_le_nom_de_l_outil_ne_cache_aucune_action_du_catalogue() -> None:
    assert OUTIL_RECHERCHE not in {action.id for action in charger_actions().actions}


@pytest.fixture
def indexee() -> Documentation:
    client, encodeur = QdrantClient(":memory:"), FauxEncodeur()
    publier_index(client, [lire_fiche(FICHE, charger_actions())], encodeur, "intelliops_knowledge")
    return Documentation(client, encodeur, "intelliops_knowledge", top_k=2, seuil=0.0)


def en_cours(documentation: Documentation, **valeurs: Any) -> RechercheEnCours:
    reglages: dict[str, Any] = {"type_incident": IncidentType.INFRASTRUCTURE, "max_recherches": 3}
    reglages.update(valeurs)
    return RechercheEnCours(documentation, **reglages)


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_les_nouveaux_passages_continuent_la_numerotation(indexee: Documentation) -> None:
    depart = indexee.chercher_question("memory", IncidentType.INFRASTRUCTURE).passages
    recherche = en_cours(indexee, passages=list(depart))

    contenu = recherche.executer({"question": "container memory limit"})

    assert contenu.startswith("<documentation>\n[D3] ")
    assert "[D1]" not in contenu
    assert len(recherche.passages) == 4
    assert len({(p.fiche_id, p.section) for p in recherche.passages}) == 4
    assert recherche.recherches == 1


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_rien_de_nouveau_aucun_passage_renvoye(indexee: Documentation) -> None:
    recherche = en_cours(indexee, max_recherches=5)
    for _ in range(3):  # 5 sections, 2 par recherche : tout est fourni après 3 recherches
        recherche.executer({"question": "container memory"})

    assert recherche.executer({"question": "container memory"}) == AUCUN_NOUVEAU_PASSAGE
    assert len(recherche.passages) == 5


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_le_filtre_reste_celui_du_code(indexee: Documentation) -> None:
    """Le LLM ne peut pas changer le type d'incident, même s'il l'écrit dans ses arguments."""
    recherche = en_cours(indexee, type_incident=IncidentType.PIPELINE)

    contenu = recherche.executer({"question": "memory", "type_incident": "INFRASTRUCTURE"})

    assert contenu == AUCUN_NOUVEAU_PASSAGE  # la fiche OOM n'est pas une fiche PIPELINE
    assert recherche.passages == []


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_question_trop_longue_coupee(indexee: Documentation) -> None:
    encodeur = indexee.encodeur
    assert isinstance(encodeur, FauxEncodeur)

    en_cours(indexee).executer({"question": "x" * 2000})

    assert len(encodeur.questions[-1]) == MAX_LONGUEUR_QUESTION


@pytest.mark.parametrize("arguments", [{}, {"question": "  "}, {"question": 42}])
def test_question_absente_ou_invalide(indexee: Documentation, arguments: dict[str, Any]) -> None:
    recherche = en_cours(indexee)

    assert recherche.executer(arguments) == QUESTION_ABSENTE
    assert recherche.recherches == 0


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect")
def test_limite_de_recherches(indexee: Documentation) -> None:
    recherche = en_cours(indexee, max_recherches=1)
    recherche.executer({"question": "memory"})

    assert recherche.executer({"question": "limit"}) == LIMITE_RECHERCHES
    assert recherche.recherches == 1


def test_documentation_tombee_en_cours_d_analyse() -> None:
    vide = Documentation(QdrantClient(":memory:"), FauxEncodeur(), "absent", top_k=2, seuil=0.0)

    assert en_cours(vide).executer({"question": "memory"}) == DOCUMENTATION_INDISPONIBLE
