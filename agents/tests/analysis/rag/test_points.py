"""Tests des points : chaque morceau de fiche devient un point Qdrant (aucun réseau)."""

from pathlib import Path
from uuid import UUID

import pytest

from app.actions.chargement import charger_actions
from app.agents.analysis.rag.fiches import Fiche, charger_fiches, lire_fiche
from app.agents.analysis.rag.points import (
    VECTEUR_DENSE,
    VECTEUR_MOTS,
    construire_points,
    identifiant,
)

from .faux_encodeur import FauxEncodeur
from .test_fiches import DOSSIER_PROJET, FICHE


@pytest.fixture
def fiche() -> Fiche:
    return lire_fiche(FICHE, charger_actions())


def test_un_point_par_morceau_dans_l_ordre(fiche: Fiche) -> None:
    points = construire_points([fiche], FauxEncodeur())

    assert [p.payload["section"] for p in points if p.payload] == [
        m.section for m in fiche.morceaux
    ]


def test_l_encodeur_recoit_tous_les_textes_en_un_seul_lot(fiche: Fiche) -> None:
    """Un seul appel : le modèle traite les textes par lots, c'est bien plus rapide."""
    encodeur = FauxEncodeur()

    construire_points([fiche, fiche], encodeur)

    assert encodeur.lots == [[m.texte for m in fiche.morceaux] * 2]


def test_chaque_point_porte_les_deux_vecteurs_nommes(fiche: Fiche) -> None:
    encodeur = FauxEncodeur()
    attendu = encodeur.documents([fiche.morceaux[0].texte])[0]

    point = construire_points([fiche], FauxEncodeur())[0]

    assert isinstance(point.vector, dict)
    assert point.vector[VECTEUR_DENSE] == list(attendu.dense)
    creux = point.vector[VECTEUR_MOTS]
    assert creux.indices == list(attendu.creux.indices)  # type: ignore[union-attr]
    assert creux.values == list(attendu.creux.valeurs)  # type: ignore[union-attr]


def test_le_payload_garde_le_texte_et_les_metadonnees(fiche: Fiche) -> None:
    """Le texte sert au prompt ; types_incident sert au filtre de la recherche."""
    morceau = fiche.morceaux[3]

    point = construire_points([fiche], FauxEncodeur())[3]

    assert point.payload == {
        "fiche_id": "conteneur_oom",
        "version": 1,
        "section": "Remediations",
        "texte": morceau.texte,
        "types_incident": ["INFRASTRUCTURE", "BACKEND"],
    }


def test_l_identifiant_est_un_uuid_stable(fiche: Fiche) -> None:
    """Le même morceau garde toujours le même identifiant : réindexer ne crée pas de doublon."""
    premiers = [p.id for p in construire_points([fiche], FauxEncodeur())]
    seconds = [p.id for p in construire_points([fiche], FauxEncodeur())]

    assert premiers == seconds
    assert all(UUID(str(i)) for i in premiers)
    assert identifiant(fiche.morceaux[0]) == premiers[0]


def test_deux_sections_n_ont_jamais_le_meme_identifiant(fiche: Fiche) -> None:
    ids = [p.id for p in construire_points([fiche], FauxEncodeur())]

    assert len(set(ids)) == len(ids)


def test_sans_fiche_aucun_point_et_aucun_appel_au_modele() -> None:
    encodeur = FauxEncodeur()

    assert construire_points([], encodeur) == []
    assert encodeur.lots == []


def test_les_fiches_du_projet_donnent_des_points_uniques() -> None:
    fiches = charger_fiches(Path(DOSSIER_PROJET), charger_actions())

    points = construire_points(fiches, FauxEncodeur())

    assert len(points) == sum(len(f.morceaux) for f in fiches)
    assert len({p.id for p in points}) == len(points)
