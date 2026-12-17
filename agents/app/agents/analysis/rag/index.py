"""Publication de l'index RAG : collection versionnée, puis bascule de l'alias.

La recherche lit toujours l'alias (ex. « intelliops_knowledge »), jamais une collection.
Chaque contenu (fiches + modèle) a sa propre collection, nommée par son empreinte :
- rien n'a changé : la collection existe déjà, on ne fait rien (pas de nouvel encodage) ;
- une fiche ou le modèle a changé : on construit une nouvelle collection à côté,
  on la vérifie, puis on bascule l'alias en une seule opération (atomique).
L'ancienne collection reste un temps (retour en arrière possible), les plus vieilles
sont supprimées.
"""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from qdrant_client import QdrantClient, models

from .encodeurs import Encodeur
from .fiches import Fiche
from .points import VECTEUR_DENSE, VECTEUR_MOTS, construire_points

SEPARATEUR = "__"
CHAMPS_INDEXES = ("types_incident", "fiche_id")  # champs utilisés comme filtres à la recherche


class IndexationInvalide(Exception):
    """L'index ne peut pas être publié ; l'alias n'a pas bougé."""


@dataclass(frozen=True)
class Publication:
    """Résultat d'une publication."""

    collection: str
    creee: bool  # False : le contenu n'avait pas changé
    nombre_points: int


def empreinte(fiches: Sequence[Fiche], encodeur: Encodeur) -> str:
    """12 caractères qui changent dès qu'un morceau, ses métadonnées ou le modèle change."""
    contenu = {
        "modele": encodeur.nom,
        "dimension": encodeur.dimension,
        "morceaux": sorted(
            [m.fiche_id, m.version, m.section, m.texte, [str(t) for t in m.types_incident]]
            for fiche in fiches
            for m in fiche.morceaux
        ),
    }
    texte = json.dumps(contenu, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]


def nom_collection(alias: str, encodeur: Encodeur, valeur_empreinte: str) -> str:
    """Ex. intelliops_knowledge__qwen_qwen3_embedding_0_6b_q__3f2a9c1b7d40."""
    modele = re.sub(r"[^a-z0-9]+", "_", encodeur.nom.lower()).strip("_")
    return f"{alias}{SEPARATEUR}{modele}{SEPARATEUR}{valeur_empreinte}"


def cible_alias(client: QdrantClient, alias: str) -> str | None:
    """La collection vers laquelle pointe l'alias, ou None s'il n'existe pas encore."""
    for description in client.get_aliases().aliases:
        if description.alias_name == alias:
            return description.collection_name
    return None


def _est_complete(client: QdrantClient, collection: str, attendu: int) -> bool:
    return client.count(collection, exact=True).count == attendu


def _creer(client: QdrantClient, collection: str, encodeur: Encodeur) -> None:
    client.create_collection(
        collection,
        vectors_config={
            VECTEUR_DENSE: models.VectorParams(
                size=encodeur.dimension, distance=models.Distance.COSINE
            )
        },
        # IDF : un mot rare (ex. « OOMKilled ») pèse plus qu'un mot fréquent.
        sparse_vectors_config={
            VECTEUR_MOTS: models.SparseVectorParams(modifier=models.Modifier.IDF)
        },
    )
    for champ in CHAMPS_INDEXES:
        client.create_payload_index(collection, champ, models.PayloadSchemaType.KEYWORD)


def _basculer(client: QdrantClient, alias: str, collection: str) -> None:
    """Supprimer puis recréer l'alias dans la même requête : la recherche ne voit jamais de trou."""
    operations: list[models.AliasOperations] = []
    if cible_alias(client, alias) is not None:
        operations.append(
            models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))
        )
    operations.append(
        models.CreateAliasOperation(
            create_alias=models.CreateAlias(collection_name=collection, alias_name=alias)
        )
    )
    client.update_collection_aliases(change_aliases_operations=operations)


def _nettoyer(client: QdrantClient, alias: str, garder: set[str]) -> None:
    """Supprime nos anciennes collections, sauf celles à garder (jamais celles des autres)."""
    for description in client.get_collections().collections:
        nom = description.name
        if nom.startswith(f"{alias}{SEPARATEUR}") and nom not in garder:
            client.delete_collection(nom)


def publier_index(
    client: QdrantClient, fiches: Sequence[Fiche], encodeur: Encodeur, alias: str
) -> Publication:
    """Rend l'alias conforme aux fiches et au modèle actuels ; sans effet si rien n'a changé."""
    attendu = sum(len(fiche.morceaux) for fiche in fiches)
    if attendu == 0:
        raise IndexationInvalide("aucun morceau de fiche à indexer")

    collection = nom_collection(alias, encodeur, empreinte(fiches, encodeur))
    precedente = cible_alias(client, alias)

    if client.collection_exists(collection) and _est_complete(client, collection, attendu):
        if precedente != collection:  # arrêt brutal juste avant la bascule
            _basculer(client, alias, collection)
        return Publication(collection=collection, creee=False, nombre_points=attendu)

    if client.collection_exists(collection):  # collection à moitié remplie : on la refait
        client.delete_collection(collection)

    _creer(client, collection, encodeur)
    client.upsert(collection, points=construire_points(fiches, encodeur), wait=True)
    if not _est_complete(client, collection, attendu):
        client.delete_collection(collection)
        raise IndexationInvalide(f"nombre de points incorrect dans {collection}")

    _basculer(client, alias, collection)
    garder = {collection} if precedente is None else {collection, precedente}
    _nettoyer(client, alias, garder)
    return Publication(collection=collection, creee=True, nombre_points=attendu)
