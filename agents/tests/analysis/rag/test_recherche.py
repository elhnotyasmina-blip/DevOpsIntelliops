"""Tests de la recherche documentaire : Qdrant en mémoire, faux encodeur, aucun réseau."""

import logging
from typing import Any

import pytest
from qdrant_client import QdrantClient

from app.actions.chargement import charger_actions
from app.agents.analysis.rag.fiches import Fiche, lire_fiche
from app.agents.analysis.rag.index import publier_index
from app.agents.analysis.rag.recherche import StatutRecherche, cosinus, rechercher
from app.catalogue.models import IncidentType

from .faux_encodeur import FauxEncodeur
from .test_fiches import FICHE

ALIAS = "intelliops_knowledge"

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")

# Une 2e fiche, d'un autre type d'incident (PIPELINE), pour tester le filtre
FICHE_PIPELINE = (
    FICHE.replace("id: conteneur_oom", "id: pipeline_timeout")
    .replace("types_incident: [INFRASTRUCTURE, BACKEND]", "types_incident: [PIPELINE]")
    .replace("runs out of memory", "exceeds its timeout")
)


@pytest.fixture
def fiches() -> list[Fiche]:
    catalogue = charger_actions()
    return [lire_fiche(FICHE, catalogue), lire_fiche(FICHE_PIPELINE, catalogue)]


@pytest.fixture
def client(fiches: list[Fiche]) -> QdrantClient:
    client = QdrantClient(":memory:")
    publier_index(client, fiches, FauxEncodeur(), ALIAS)
    return client


def chercher(client: Any, question: str, **options: Any) -> Any:
    reglages: dict[str, Any] = {
        "type_incident": IncidentType.INFRASTRUCTURE,
        "top_k": 4,
        "seuil": 0.0,
    }
    reglages.update(options)
    return rechercher(client, FauxEncodeur(), ALIAS, question, **reglages)


def test_le_passage_identique_a_la_question_arrive_en_tete(
    client: QdrantClient, fiches: list[Fiche]
) -> None:
    morceau = fiches[0].morceaux[2]  # « Causes and triggers »

    resultat = chercher(client, morceau.texte)

    assert resultat.statut is StatutRecherche.PASSAGES_TROUVES
    premier = resultat.passages[0]
    assert (premier.fiche_id, premier.section, premier.version) == (
        "conteneur_oom",
        morceau.section,
        1,
    )
    assert premier.texte == morceau.texte
    assert premier.score == pytest.approx(1.0)


def test_filtre_par_type_d_incident(client: QdrantClient, fiches: list[Fiche]) -> None:
    """Même avec le texte exact d'une fiche OOM, une recherche PIPELINE ne la ramène pas."""
    resultat = chercher(client, fiches[0].morceaux[0].texte, type_incident=IncidentType.PIPELINE)

    assert resultat.passages
    assert {p.fiche_id for p in resultat.passages} == {"pipeline_timeout"}


def test_au_plus_top_k_passages(client: QdrantClient, fiches: list[Fiche]) -> None:
    resultat = chercher(client, fiches[0].morceaux[0].texte, top_k=2)

    assert len(resultat.passages) == 2


def test_le_seuil_ecarte_les_passages_trop_loin(client: QdrantClient, fiches: list[Fiche]) -> None:
    """Seuil très haut : seul le passage identique à la question reste."""
    morceau = fiches[0].morceaux[1]

    resultat = chercher(client, morceau.texte, seuil=0.999)

    assert [p.section for p in resultat.passages] == [morceau.section]


def test_aucun_passage_pertinent(client: QdrantClient) -> None:
    resultat = chercher(client, "certificate has expired for host api.example", seuil=0.999)

    assert resultat.statut is StatutRecherche.AUCUN_PASSAGE_PERTINENT
    assert resultat.passages == ()


def test_type_sans_fiche_aucun_passage_pertinent(client: QdrantClient) -> None:
    """Pas de fiche pour ce type : c'est un manque de contenu, pas une panne."""
    resultat = chercher(client, "model drift detected", type_incident=IncidentType.AI)

    assert resultat.statut is StatutRecherche.AUCUN_PASSAGE_PERTINENT


def test_scores_entre_0_et_1_dans_l_ordre_de_la_fusion(
    client: QdrantClient, fiches: list[Fiche]
) -> None:
    resultat = chercher(client, fiches[0].morceaux[0].texte)

    assert all(0.0 <= p.score <= 1.0 for p in resultat.passages)
    assert resultat.passages[0].section == fiches[0].morceaux[0].section


def test_alias_absent_documentation_indisponible() -> None:
    """Indexation jamais lancée : l'analyse doit continuer sans RAG."""
    resultat = chercher(QdrantClient(":memory:"), "OOMKilled")

    assert resultat.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE
    assert resultat.passages == ()


class ClientEnPanne:
    def __init__(self, message: str) -> None:
        self.message = message

    def query_points(self, *args: Any, **kwargs: Any) -> Any:
        raise ConnectionError(self.message)


def test_qdrant_en_panne_sans_detail_dans_les_journaux(caplog: pytest.LogCaptureFixture) -> None:
    secret = "cle-" + "x" * 12  # construit à l'exécution : aucun secret dans le code
    caplog.set_level(logging.WARNING)

    resultat = chercher(ClientEnPanne(f"http://qdrant?api-key={secret}"), "OOMKilled")

    assert resultat.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE
    assert "ConnectionError" in caplog.text
    assert secret not in caplog.text


class EncodeurEnPanne(FauxEncodeur):
    def question(self, texte: str) -> Any:
        raise RuntimeError("modèle non chargé")


def test_encodeur_en_panne_documentation_indisponible(client: QdrantClient) -> None:
    resultat = rechercher(
        client,
        EncodeurEnPanne(),
        ALIAS,
        "OOMKilled",
        type_incident=IncidentType.INFRASTRUCTURE,
        top_k=4,
        seuil=0.0,
    )

    assert resultat.statut is StatutRecherche.DOCUMENTATION_INDISPONIBLE


@pytest.mark.parametrize(
    ("question", "options"),
    [("   ", {}), ("OOMKilled", {"top_k": 0}), ("OOMKilled", {"seuil": 1.5})],
)
def test_parametres_invalides_refuses(
    client: QdrantClient, question: str, options: dict[str, Any]
) -> None:
    """Erreur de programmation de l'appelant : on la signale, on ne la cache pas."""
    with pytest.raises(ValueError):
        chercher(client, question, **options)


@pytest.mark.parametrize(
    ("a", "b", "attendu"),
    [
        ([1.0, 0.0], [2.0, 0.0], 1.0),  # même direction : la longueur ne compte pas
        ([1.0, 0.0], [0.0, 1.0], 0.0),  # sans rapport
        ([1.0, 0.0], [-1.0, 0.0], 0.0),  # opposé : ramené à 0
        ([0.0, 0.0], [1.0, 0.0], 0.0),  # vecteur nul : pas de division par zéro
    ],
)
def test_cosinus(a: list[float], b: list[float], attendu: float) -> None:
    assert cosinus(a, b) == pytest.approx(attendu)
