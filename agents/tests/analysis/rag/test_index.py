"""Tests de la publication de l'index : Qdrant en mémoire, faux encodeur, aucun réseau."""

import pytest
from qdrant_client import QdrantClient, models

from app.actions.chargement import charger_actions
from app.agents.analysis.rag.fiches import Fiche, lire_fiche
from app.agents.analysis.rag.index import (
    IndexationInvalide,
    cible_alias,
    empreinte,
    nom_collection,
    publier_index,
)
from app.agents.analysis.rag.points import VECTEUR_DENSE, VECTEUR_MOTS

from .faux_encodeur import FauxEncodeur
from .test_fiches import FICHE

ALIAS = "intelliops_knowledge"

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


def fiche_version(version: int) -> Fiche:
    return lire_fiche(FICHE.replace("version: 1", f"version: {version}"), charger_actions())


@pytest.fixture
def client() -> QdrantClient:
    return QdrantClient(":memory:")


def collections(client: QdrantClient) -> set[str]:
    return {c.name for c in client.get_collections().collections}


def test_premiere_publication_cree_la_collection_et_l_alias(client: QdrantClient) -> None:
    fiche = fiche_version(1)

    publication = publier_index(client, [fiche], FauxEncodeur(), ALIAS)

    assert publication.creee
    assert cible_alias(client, ALIAS) == publication.collection
    assert client.count(ALIAS, exact=True).count == len(fiche.morceaux)


def test_rien_n_a_change_aucun_encodage(client: QdrantClient) -> None:
    """Relancer la commande sans changement ne coûte rien : pas de nouvel encodage."""
    publier_index(client, [fiche_version(1)], FauxEncodeur(), ALIAS)
    encodeur = FauxEncodeur()

    publication = publier_index(client, [fiche_version(1)], encodeur, ALIAS)

    assert not publication.creee
    assert encodeur.lots == []
    assert len(collections(client)) == 1


def test_fiche_modifiee_nouvelle_collection_et_ancienne_gardee(client: QdrantClient) -> None:
    ancienne = publier_index(client, [fiche_version(1)], FauxEncodeur(), ALIAS)

    nouvelle = publier_index(client, [fiche_version(2)], FauxEncodeur(), ALIAS)

    assert nouvelle.creee
    assert nouvelle.collection != ancienne.collection
    assert cible_alias(client, ALIAS) == nouvelle.collection
    assert collections(client) == {ancienne.collection, nouvelle.collection}


def test_seule_la_precedente_est_gardee(client: QdrantClient) -> None:
    v1 = publier_index(client, [fiche_version(1)], FauxEncodeur(), ALIAS)
    v2 = publier_index(client, [fiche_version(2)], FauxEncodeur(), ALIAS)

    v3 = publier_index(client, [fiche_version(3)], FauxEncodeur(), ALIAS)

    assert collections(client) == {v2.collection, v3.collection}
    assert v1.collection not in collections(client)


def test_changer_de_modele_change_la_collection() -> None:
    fiche = fiche_version(1)
    qwen = FauxEncodeur(nom="Qwen/Qwen3-Embedding-0.6B-Q")
    e5 = FauxEncodeur(nom="intfloat/multilingual-e5-large")

    nom_qwen = nom_collection(ALIAS, qwen, empreinte([fiche], qwen))

    assert nom_qwen.startswith(f"{ALIAS}__qwen_qwen3_embedding_0_6b_q__")
    assert empreinte([fiche], qwen) != empreinte([fiche], e5)


def test_empreinte_ne_depend_pas_de_l_ordre_des_fiches() -> None:
    a, b = fiche_version(1), lire_fiche(FICHE.replace("id: ", "id: autre_"), charger_actions())
    encodeur = FauxEncodeur()

    assert empreinte([a, b], encodeur) == empreinte([b, a], encodeur)


def test_configuration_de_la_collection(client: QdrantClient) -> None:
    encodeur = FauxEncodeur(dimension=8)

    publication = publier_index(client, [fiche_version(1)], encodeur, ALIAS)

    params = client.get_collection(publication.collection).config.params
    assert isinstance(params.vectors, dict)
    assert params.vectors[VECTEUR_DENSE].size == 8
    assert params.vectors[VECTEUR_DENSE].distance == models.Distance.COSINE
    assert params.sparse_vectors is not None
    assert params.sparse_vectors[VECTEUR_MOTS].modifier == models.Modifier.IDF


def test_aucune_fiche_refusee_et_rien_cree(client: QdrantClient) -> None:
    """Un index vide ferait croire qu'aucune fiche ne correspond : on refuse."""
    with pytest.raises(IndexationInvalide):
        publier_index(client, [], FauxEncodeur(), ALIAS)

    assert collections(client) == set()


def test_collection_a_moitie_remplie_reconstruite(client: QdrantClient) -> None:
    """Arrêt brutal pendant l'envoi : la collection existe mais est incomplète."""
    fiche, encodeur = fiche_version(1), FauxEncodeur()
    nom = nom_collection(ALIAS, encodeur, empreinte([fiche], encodeur))
    client.create_collection(
        nom,
        vectors_config={
            VECTEUR_DENSE: models.VectorParams(size=4, distance=models.Distance.COSINE)
        },
    )

    publication = publier_index(client, [fiche], encodeur, ALIAS)

    assert publication.creee
    assert client.count(ALIAS, exact=True).count == len(fiche.morceaux)


def test_compte_faux_alias_inchange_et_collection_supprimee(
    client: QdrantClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ancienne = publier_index(client, [fiche_version(1)], FauxEncodeur(), ALIAS)
    monkeypatch.setattr(client, "count", lambda *a, **k: models.CountResult(count=0))

    with pytest.raises(IndexationInvalide):
        publier_index(client, [fiche_version(2)], FauxEncodeur(), ALIAS)

    assert cible_alias(client, ALIAS) == ancienne.collection
    assert collections(client) == {ancienne.collection}


def test_les_collections_des_autres_ne_sont_jamais_touchees(client: QdrantClient) -> None:
    client.create_collection(
        "memoire_incidents",
        vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE),
    )

    for version in (1, 2, 3):
        publier_index(client, [fiche_version(version)], FauxEncodeur(), ALIAS)

    assert "memoire_incidents" in collections(client)


def test_la_recherche_hybride_fonctionne_par_l_alias(client: QdrantClient) -> None:
    """Preuve que la collection est utilisable : dense + mots exacts fusionnés (RRF)."""
    fiche, encodeur = fiche_version(1), FauxEncodeur()
    publier_index(client, [fiche], encodeur, ALIAS)
    question = encodeur.question(fiche.morceaux[0].texte)

    resultat = client.query_points(
        ALIAS,
        prefetch=[
            models.Prefetch(query=list(question.dense), using=VECTEUR_DENSE, limit=5),
            models.Prefetch(
                query=models.SparseVector(
                    indices=list(question.creux.indices), values=list(question.creux.valeurs)
                ),
                using=VECTEUR_MOTS,
                limit=5,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=1,
    )

    assert resultat.points[0].payload is not None
    assert resultat.points[0].payload["section"] == fiche.morceaux[0].section


def test_collection_complete_mais_alias_absent_on_bascule(client: QdrantClient) -> None:
    """Arrêt brutal entre la vérification et la bascule : on rebascule sans réencoder."""
    publication = publier_index(client, [fiche_version(1)], FauxEncodeur(), ALIAS)
    client.update_collection_aliases(
        change_aliases_operations=[
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=ALIAS))
        ]
    )
    encodeur = FauxEncodeur()

    relance = publier_index(client, [fiche_version(1)], encodeur, ALIAS)

    assert not relance.creee
    assert encodeur.lots == []
    assert cible_alias(client, ALIAS) == publication.collection
