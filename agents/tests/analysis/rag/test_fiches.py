"""Tests des fiches de connaissances : format, validation, découpage (aucun réseau)."""

from pathlib import Path

import pytest

from app.actions.chargement import charger_actions
from app.actions.models import CatalogueActions
from app.agents.analysis.rag.fiches import (
    MAX_LONGUEUR_SECTION,
    SECTIONS,
    FicheInvalide,
    charger_fiches,
    lire_fiche,
)
from app.catalogue.models import IncidentType

ENTETE = """---
id: conteneur_oom
titre: Container restarting in a loop because it runs out of memory
version: 1
langue: en
types_incident: [INFRASTRUCTURE, BACKEND]
sources_evenement: [DOCKER, KUBERNETES]
actions: [get_container_state, update_memory_limit]
sources:
  - titre: Docker, Resource constraints
    url: https://docs.docker.com/engine/containers/resource_constraints/
    licence: Apache-2.0
    consulte_le: 2026-12-16
---
"""

CORPS = """
# Container restarting in a loop because it runs out of memory

## Symptoms
The container restarts in a loop.

## Checks
Read the container state (get_container_state): OOMKilled is true.

## Causes and triggers
The memory used exceeds the container memory limit.

## Remediations
Check the application for a memory leak, then raise the limit (update_memory_limit).

## Never do
Disable the OOM killer (--oom-kill-disable).
"""

FICHE = ENTETE + CORPS


@pytest.fixture
def catalogue() -> CatalogueActions:
    return charger_actions()


def test_une_fiche_valide_donne_un_morceau_par_section(catalogue: CatalogueActions) -> None:
    fiche = lire_fiche(FICHE, catalogue)

    assert fiche.entete.id == "conteneur_oom"
    assert [m.section for m in fiche.morceaux] == list(SECTIONS)
    assert fiche.morceaux[0].types_incident == (IncidentType.INFRASTRUCTURE, IncidentType.BACKEND)


def test_chaque_morceau_garde_le_titre_de_la_fiche(catalogue: CatalogueActions) -> None:
    """Sans le titre, « raise the limit » ne dirait pas de quelle limite il s'agit."""
    remediations = lire_fiche(FICHE, catalogue).morceaux[3]

    assert remediations.texte.startswith(
        "Container restarting in a loop because it runs out of memory — Remediations\n"
    )
    assert "update_memory_limit" in remediations.texte


def test_sans_en_tete_refusee(catalogue: CatalogueActions) -> None:
    with pytest.raises(FicheInvalide, match="en-tête YAML absent"):
        lire_fiche(CORPS, catalogue)


def test_sans_source_officielle_refusee(catalogue: CatalogueActions) -> None:
    """Une fiche sans source serait écrite de mémoire : refusée."""
    sans_source = FICHE.split("sources:\n")[0] + "sources: []\n---\n" + CORPS

    with pytest.raises(FicheInvalide, match="sources"):
        lire_fiche(sans_source, catalogue)


def test_source_non_https_refusee(catalogue: CatalogueActions) -> None:
    http = FICHE.replace("https://docs.docker.com", "http://docs.docker.com")

    with pytest.raises(FicheInvalide, match="https"):
        lire_fiche(http, catalogue)


def test_action_absente_du_catalogue_refusee(catalogue: CatalogueActions) -> None:
    inventee = FICHE.replace("update_memory_limit]", "delete_database]")

    with pytest.raises(FicheInvalide, match="delete_database"):
        lire_fiche(inventee, catalogue)


def test_champ_inconnu_refuse(catalogue: CatalogueActions) -> None:
    with pytest.raises(FicheInvalide, match="en-tête invalide"):
        lire_fiche(FICHE.replace("langue: en", "langue: en\nauteur: moi"), catalogue)


def test_fiche_en_francais_refusee(catalogue: CatalogueActions) -> None:
    """Une seule langue pour toutes les fiches : la recherche par mots exacts en dépend."""
    with pytest.raises(FicheInvalide, match="en-tête invalide"):
        lire_fiche(FICHE.replace("langue: en", "langue: fr"), catalogue)


@pytest.mark.parametrize("section", SECTIONS)
def test_section_manquante_refusee(catalogue: CatalogueActions, section: str) -> None:
    sans = FICHE.replace(f"## {section}\n", "")

    with pytest.raises(FicheInvalide, match="sections attendues"):
        lire_fiche(sans, catalogue)


def test_section_vide_refusee(catalogue: CatalogueActions) -> None:
    vide = FICHE.replace("The container restarts in a loop.\n", "")

    with pytest.raises(FicheInvalide, match="section vide : Symptoms"):
        lire_fiche(vide, catalogue)


def test_section_trop_longue_refusee(catalogue: CatalogueActions) -> None:
    longue = FICHE.replace("The container restarts in a loop.", "x" * (MAX_LONGUEUR_SECTION + 1))

    with pytest.raises(FicheInvalide, match="trop longue"):
        lire_fiche(longue, catalogue)


def test_charger_un_dossier(tmp_path: Path, catalogue: CatalogueActions) -> None:
    (tmp_path / "conteneur_oom.md").write_text(FICHE, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignoré : pas une fiche", encoding="utf-8")

    fiches = charger_fiches(tmp_path, catalogue)

    assert [f.entete.id for f in fiches] == ["conteneur_oom"]


def test_le_nom_du_fichier_fautif_est_dans_l_erreur(
    tmp_path: Path, catalogue: CatalogueActions
) -> None:
    (tmp_path / "cassee.md").write_text(CORPS, encoding="utf-8")

    with pytest.raises(FicheInvalide, match="cassee.md"):
        charger_fiches(tmp_path, catalogue)


def test_id_en_double_refuse(tmp_path: Path, catalogue: CatalogueActions) -> None:
    (tmp_path / "a.md").write_text(FICHE, encoding="utf-8")
    (tmp_path / "b.md").write_text(FICHE, encoding="utf-8")

    with pytest.raises(FicheInvalide, match="en double"):
        charger_fiches(tmp_path, catalogue)


DOSSIER_PROJET = Path(__file__).parents[3] / "knowledge"
"""Le dossier des fiches livrées avec l'Agent 2 (copié dans l'image Docker)."""


def test_les_fiches_du_projet_sont_valides(catalogue: CatalogueActions) -> None:
    fiches = charger_fiches(DOSSIER_PROJET, catalogue)

    assert "conteneur_oom" in {fiche.entete.id for fiche in fiches}
