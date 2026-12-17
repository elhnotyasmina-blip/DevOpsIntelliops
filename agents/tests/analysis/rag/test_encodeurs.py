"""Tests des encodeurs : préfixes, ordre, contrôles (faux modèles, aucun téléchargement)."""

from collections.abc import Iterable
from dataclasses import dataclass, field

import pytest

from app.agents.analysis.rag.encodeurs import (
    INSTRUCTION_RECHERCHE,
    EncodageInvalide,
    EncodeurFastEmbed,
    ModeleNonSupporte,
    creer_encodeur,
)

QWEN3 = "Qwen/Qwen3-Embedding-0.6B-Q"
E5 = "intfloat/multilingual-e5-large"


@dataclass
class FauxDense:
    """Imite TextEmbedding de fastembed : garde les textes reçus, renvoie des vecteurs fixes."""

    dimension: int = 3
    recus: list[str] = field(default_factory=list)

    def embed(self, documents: Iterable[str]) -> Iterable[list[float]]:
        textes = list(documents)
        self.recus.extend(textes)
        return [[float(len(t))] + [0.0] * (self.dimension - 1) for t in textes]


@dataclass
class FauxMotsPonderes:
    """Imite le SparseEmbedding de fastembed (indices et valeurs)."""

    indices: list[int]
    values: list[float]


@dataclass
class FauxCreux:
    """Imite Bm25 de fastembed : embed pour les documents, query_embed pour la question."""

    documents_recus: list[str] = field(default_factory=list)
    questions_recues: list[str] = field(default_factory=list)

    def embed(self, documents: Iterable[str]) -> Iterable[FauxMotsPonderes]:
        textes = list(documents)
        self.documents_recus.extend(textes)
        return [FauxMotsPonderes(indices=[7, 42], values=[1.5, 0.5]) for _ in textes]

    def query_embed(self, query: str) -> Iterable[FauxMotsPonderes]:
        self.questions_recues.append(query)
        return [FauxMotsPonderes(indices=[42], values=[1.0])]


def encodeur(nom: str = QWEN3) -> tuple[EncodeurFastEmbed, FauxDense, FauxCreux]:
    dense, creux = FauxDense(), FauxCreux()
    return EncodeurFastEmbed(nom, dimension=3, dense=dense, creux=creux), dense, creux


def test_un_encodage_par_document_dans_le_meme_ordre() -> None:
    enc, _, _ = encodeur()

    encodages = enc.documents(["a", "bbb"])

    assert [e.dense for e in encodages] == [(1.0, 0.0, 0.0), (3.0, 0.0, 0.0)]
    assert encodages[0].creux.indices == (7, 42)
    assert encodages[0].creux.valeurs == (1.5, 0.5)


def test_les_documents_qwen3_sont_encodes_sans_instruction() -> None:
    enc, dense, creux = encodeur()

    enc.documents(["OOMKilled container"])

    assert dense.recus == ["OOMKilled container"]
    assert creux.documents_recus == ["OOMKilled container"]


def test_la_question_qwen3_porte_l_instruction() -> None:
    """fastembed n'ajoute pas l'instruction : sans elle, la recherche baisse sans erreur visible."""
    enc, dense, _ = encodeur()

    enc.question("container exited 137")

    assert dense.recus == [f"Instruct: {INSTRUCTION_RECHERCHE}\nQuery:container exited 137"]


def test_bm25_ne_voit_jamais_l_instruction() -> None:
    """Les mots de l'instruction fausseraient la recherche par mots exacts."""
    enc, _, creux = encodeur()

    encodage = enc.question("container exited 137")

    assert creux.questions_recues == ["container exited 137"]
    assert creux.documents_recus == []
    assert encodage.creux.indices == (42,)


def test_e5_prefixe_les_documents_et_la_question() -> None:
    enc, dense, _ = encodeur(E5)

    enc.documents(["fiche"])
    enc.question("incident")

    assert dense.recus == ["passage: fiche", "query: incident"]


def test_modele_sans_prefixes_connus_refuse() -> None:
    """Un modèle inconnu pourrait exiger un préfixe qu'on oublierait : refusé."""
    with pytest.raises(ModeleNonSupporte, match="BAAI/bge-small-en-v1.5"):
        encodeur("BAAI/bge-small-en-v1.5")


def test_creer_encodeur_refuse_avant_tout_telechargement() -> None:
    with pytest.raises(ModeleNonSupporte):
        creer_encodeur("BAAI/bge-small-en-v1.5")


def test_dimension_inattendue_refusee() -> None:
    dense, creux = FauxDense(dimension=2), FauxCreux()
    enc = EncodeurFastEmbed(QWEN3, dimension=3, dense=dense, creux=creux)

    with pytest.raises(EncodageInvalide, match="dimension"):
        enc.documents(["a"])


def test_nombre_de_vecteurs_inattendu_refuse() -> None:
    """Un vecteur manquant décalerait tous les textes : refusé."""
    enc, dense, _ = encodeur()
    dense.embed = lambda documents: [[1.0, 0.0, 0.0]]  # type: ignore[method-assign]

    with pytest.raises(EncodageInvalide, match="nombre"):
        enc.documents(["a", "b"])
