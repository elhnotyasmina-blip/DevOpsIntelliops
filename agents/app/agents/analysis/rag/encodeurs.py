"""Encodeurs : transforment un texte en vecteurs pour la recherche.

Deux représentations par texte : le sens (vecteur dense, modèle d'embedding) et les mots
exacts (vecteur creux, BM25). Le même encodeur sert à l'ingestion (documents) et à chaque
incident (question) : des vecteurs de deux modèles différents ne sont pas comparables.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

INSTRUCTION_RECHERCHE = (
    "Given a DevOps incident event, retrieve runbook passages that help diagnose and fix it"
)
"""La tâche décrite au modèle Qwen3, côté question seulement."""


@dataclass(frozen=True)
class Prefixes:
    """Ce que le modèle attend devant une question et devant un document."""

    question: str
    document: str


PREFIXES: dict[str, Prefixes] = {
    # fiche du modèle dans fastembed : « Instruct: {task_description}\nQuery:{query} »
    "Qwen/Qwen3-Embedding-0.6B-Q": Prefixes(
        question=f"Instruct: {INSTRUCTION_RECHERCHE}\nQuery:", document=""
    ),
    # fiche du modèle (intfloat) : « query: » et « passage: »
    "intfloat/multilingual-e5-large": Prefixes(question="query: ", document="passage: "),
    # fiche du modèle (BAAI) : instruction recommandée côté question
    "BAAI/bge-base-en-v1.5": Prefixes(
        question="Represent this sentence for searching relevant passages: ", document=""
    ),
}
"""Les modèles acceptés. fastembed 0.9.1 n'ajoute aucun de ces préfixes : c'est à nous."""

MODELE_MOTS_EXACTS = "Qdrant/bm25"
LANGUE_MOTS_EXACTS = "english"  # la langue des fiches


class ModeleNonSupporte(Exception):
    """Modèle sans préfixes connus : on refuse plutôt que de dégrader la recherche en silence."""


class EncodageInvalide(Exception):
    """Le modèle a renvoyé des vecteurs inattendus (nombre ou dimension)."""


@dataclass(frozen=True)
class VecteurCreux:
    """Les mots exacts : le numéro de chaque mot et son poids."""

    indices: tuple[int, ...]
    valeurs: tuple[float, ...]


@dataclass(frozen=True)
class Encodage:
    """Les deux représentations d'un texte."""

    dense: tuple[float, ...]
    creux: VecteurCreux


class Encodeur(Protocol):
    """Ce dont l'indexation et la recherche ont besoin (un faux encodeur dans les tests)."""

    nom: str
    dimension: int

    def documents(self, textes: Sequence[str]) -> list[Encodage]: ...

    def question(self, texte: str) -> Encodage: ...


class ModeleDense(Protocol):
    """La partie de TextEmbedding (fastembed) qu'on utilise."""

    def embed(self, documents: Iterable[str]) -> Iterable[Any]: ...


class ModeleCreux(Protocol):
    """La partie de SparseTextEmbedding (fastembed) qu'on utilise."""

    def embed(self, documents: Iterable[str]) -> Iterable[Any]: ...

    def query_embed(self, query: str) -> Iterable[Any]: ...


def prefixes(nom: str) -> Prefixes:
    """Les préfixes du modèle, ou ModeleNonSupporte."""
    if nom not in PREFIXES:
        acceptes = ", ".join(PREFIXES)
        raise ModeleNonSupporte(f"modèle d'embedding non supporté : {nom} (acceptés : {acceptes})")
    return PREFIXES[nom]


class EncodeurFastEmbed:
    """Encodeur de production : un modèle dense et BM25, chargés par fastembed."""

    def __init__(self, nom: str, dimension: int, dense: ModeleDense, creux: ModeleCreux) -> None:
        self._prefixes = prefixes(nom)
        self.nom = nom
        self.dimension = dimension
        self._dense = dense
        self._creux = creux

    def documents(self, textes: Sequence[str]) -> list[Encodage]:
        """Ingestion : un encodage par texte, dans le même ordre."""
        denses = list(self._dense.embed([self._prefixes.document + t for t in textes]))
        creux = list(self._creux.embed(list(textes)))
        if len(denses) != len(textes) or len(creux) != len(textes):
            raise EncodageInvalide(
                f"nombre de vecteurs inattendu : {len(textes)} textes, "
                f"{len(denses)} denses, {len(creux)} creux"
            )
        return [self._encodage(d, c) for d, c in zip(denses, creux, strict=True)]

    def question(self, texte: str) -> Encodage:
        """Incident : l'instruction va au modèle dense seulement, jamais à BM25."""
        dense = list(self._dense.embed([self._prefixes.question + texte]))
        creux = list(self._creux.query_embed(texte))
        if len(dense) != 1 or len(creux) != 1:
            raise EncodageInvalide("nombre de vecteurs inattendu pour la question")
        return self._encodage(dense[0], creux[0])

    def _encodage(self, dense: Iterable[Any], creux: Any) -> Encodage:
        vecteur = tuple(float(x) for x in dense)
        if len(vecteur) != self.dimension:
            raise EncodageInvalide(
                f"dimension inattendue : {len(vecteur)} au lieu de {self.dimension}"
            )
        return Encodage(
            dense=vecteur,
            creux=VecteurCreux(
                indices=tuple(int(i) for i in creux.indices),
                valeurs=tuple(float(v) for v in creux.values),
            ),
        )


def creer_encodeur(nom: str, dossier_cache: str | None = None) -> EncodeurFastEmbed:
    """Charge les modèles (une fois, au démarrage).

    Un modèle inconnu est refusé avant tout téléchargement.
    """
    prefixes(nom)
    from fastembed import SparseTextEmbedding, TextEmbedding  # lourd : chargé seulement ici

    dense = TextEmbedding(model_name=nom, cache_dir=dossier_cache)
    creux = SparseTextEmbedding(
        model_name=MODELE_MOTS_EXACTS, cache_dir=dossier_cache, language=LANGUE_MOTS_EXACTS
    )
    return EncodeurFastEmbed(nom, dimension=dense.embedding_size, dense=dense, creux=creux)
