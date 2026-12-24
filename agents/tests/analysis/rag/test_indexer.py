"""Tests de la commande d'indexation : faux encodeur, Qdrant en mémoire, aucun réseau."""

import logging
import secrets
from pathlib import Path

import pytest
from pydantic import SecretStr
from qdrant_client import QdrantClient

from app.agents.analysis.rag.encodeurs import MODELE_MOTS_EXACTS, Encodeur, prefixes
from app.agents.analysis.rag.index import cible_alias
from app.agents.analysis.rag.indexer import (
    QdrantIndisponible,
    attendre_qdrant,
    creer_client,
    main,
)
from app.config import Settings

from .faux_encodeur import FauxEncodeur
from .test_fiches import DOSSIER_PROJET

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")

DOCKERFILE = Path(__file__).parents[3] / "Dockerfile"
MODELE_PAR_DEFAUT = Settings.model_fields["rag_embedding_model"].default


def reglages(dossier: Path = DOSSIER_PROJET) -> Settings:
    return Settings(rag_knowledge_dir=str(dossier), rag_collection="intelliops_knowledge")


def ne_pas_attendre(_client: QdrantClient) -> None:
    return None


class FauxQdrantEnPanne:
    """Ne répond jamais, ou seulement après quelques essais."""

    def __init__(self, echecs: int) -> None:
        self.echecs = echecs
        self.appels = 0

    def get_collections(self) -> None:
        self.appels += 1
        if self.appels <= self.echecs:
            raise ConnectionError("refused")


def test_indexation_complete_puis_inchangee(caplog: pytest.LogCaptureFixture) -> None:
    client = QdrantClient(":memory:")
    caplog.set_level(logging.INFO)

    def lancer() -> int:
        return main(reglages(), lambda _nom: FauxEncodeur(), lambda _s: client, ne_pas_attendre)

    assert lancer() == 0
    assert cible_alias(client, "intelliops_knowledge") is not None
    assert lancer() == 0
    assert "créée" in caplog.text
    assert "inchangée" in caplog.text


def test_le_modele_demande_est_celui_de_la_configuration() -> None:
    demandes: list[str] = []

    def fabrique(nom: str) -> Encodeur:
        demandes.append(nom)
        return FauxEncodeur(nom=nom)

    client = QdrantClient(":memory:")
    main(reglages(), fabrique, lambda _s: client, ne_pas_attendre)

    assert demandes == [reglages().rag_embedding_model]


def test_fiche_invalide_echec_avant_de_charger_le_modele(tmp_path: Path) -> None:
    (tmp_path / "cassee.md").write_text("pas d'en-tête", encoding="utf-8")
    demandes: list[str] = []

    def fabrique(nom: str) -> Encodeur:
        demandes.append(nom)
        return FauxEncodeur()

    code = main(reglages(tmp_path), fabrique, lambda _s: QdrantClient(":memory:"), ne_pas_attendre)

    assert code == 1
    assert demandes == []


def test_qdrant_indisponible_code_1(caplog: pytest.LogCaptureFixture) -> None:
    def en_panne(_client: QdrantClient) -> None:
        raise QdrantIndisponible("Qdrant injoignable après 10 essais")

    code = main(
        reglages(), lambda _n: FauxEncodeur(), lambda _s: QdrantClient(":memory:"), en_panne
    )

    assert code == 1
    assert "Qdrant injoignable" in caplog.text


def test_erreur_inattendue_le_message_n_est_pas_journalise(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Le message d'une erreur inconnue peut contenir une URL avec mot de passe."""
    secret = secrets.token_hex(8)

    def client_qui_casse(_s: Settings) -> QdrantClient:
        raise RuntimeError(f"http://admin:{secret}@qdrant:6333 refused")

    code = main(reglages(), lambda _n: FauxEncodeur(), client_qui_casse, ne_pas_attendre)

    assert code == 1
    assert "RuntimeError" in caplog.text
    assert secret not in caplog.text


def test_attendre_qdrant_reessaie_puis_reussit() -> None:
    client = FauxQdrantEnPanne(echecs=2)
    pauses: list[float] = []

    attendre_qdrant(client, essais=5, pause_s=1.5, dormir=pauses.append)  # type: ignore[arg-type]

    assert client.appels == 3
    assert pauses == [1.5, 1.5]


def test_attendre_qdrant_abandonne_apres_le_dernier_essai() -> None:
    client = FauxQdrantEnPanne(echecs=99)
    pauses: list[float] = []

    with pytest.raises(QdrantIndisponible):
        attendre_qdrant(client, essais=3, pause_s=1.0, dormir=pauses.append)  # type: ignore[arg-type]

    assert client.appels == 3
    assert len(pauses) == 2


def test_la_cle_qdrant_n_apparait_pas_dans_la_configuration() -> None:
    cle = secrets.token_hex(8)

    assert cle not in repr(Settings(qdrant_api_key=SecretStr(cle)))


def test_le_modele_par_defaut_est_supporte() -> None:
    prefixes(MODELE_PAR_DEFAUT)  # lève ModeleNonSupporte sinon


# Le Dockerfile est exclu de l'image (.dockerignore) : ce test tourne sur le poste et dans le
# conteneur de développement (code monté), pas dans l'image de test de la CI.
@pytest.mark.skipif(not DOCKERFILE.exists(), reason="Dockerfile absent (exclu de l'image)")
def test_le_dockerfile_precharge_les_memes_modeles() -> None:
    """Hors ligne en production : un modèle non préchargé ferait échouer l'indexation."""
    contenu = DOCKERFILE.read_text(encoding="utf-8")

    assert f"ARG RAG_EMBEDDING_MODEL={MODELE_PAR_DEFAUT}\n" in contenu
    assert f"SparseTextEmbedding(model_name='{MODELE_MOTS_EXACTS}')" in contenu


def test_cle_qdrant_vide_le_client_se_cree_sans_se_connecter() -> None:
    client = creer_client(Settings(qdrant_url="http://localhost:6333", qdrant_api_key=None))

    assert isinstance(client, QdrantClient)
