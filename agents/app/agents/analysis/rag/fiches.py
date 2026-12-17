"""Fiches de connaissances sourcées : lecture, validation et découpage en morceaux.

Une fiche est un fichier Markdown : un en-tête YAML (métadonnées et sources officielles),
puis un titre et cinq sections fixes. Chaque section devient un morceau à indexer.
Le contenu est en anglais, la langue des documentations officielles et des événements :
on garde les phrases d'origine, et la recherche par mots exacts retrouve les termes des logs.
Une fiche invalide est refusée au chargement : jamais de connaissance douteuse dans le RAG.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator

from app.actions.models import CatalogueActions
from app.catalogue.models import IncidentType
from app.contracts.event import Source

SECTIONS = (
    "Symptoms",
    "Checks",
    "Causes and triggers",
    "Remediations",
    "Never do",
)
"""Les sections obligatoires, dans cet ordre."""

MAX_LONGUEUR_SECTION = 2000
"""Un morceau trop long noierait le prompt : on découpe la fiche autrement."""


class FicheInvalide(Exception):
    """La fiche ne respecte pas le format : elle n'entre pas dans le RAG."""


class SourceOfficielle(BaseModel):
    """Une page de documentation officielle d'où viennent les faits de la fiche."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    titre: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    licence: str = Field(min_length=1, max_length=50)
    consulte_le: date

    @field_validator("url")
    @classmethod
    def https_seulement(cls, url: HttpUrl) -> HttpUrl:
        if url.scheme != "https":
            raise ValueError("une source officielle s'ouvre en https")
        return url


class EnteteFiche(BaseModel):
    """Les métadonnées de la fiche (en-tête YAML)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    titre: str = Field(min_length=1, max_length=200)
    version: int = Field(ge=1)
    langue: Literal["en"]  # une seule langue : la recherche par mots exacts en dépend
    types_incident: tuple[IncidentType, ...] = Field(min_length=1)
    sources_evenement: tuple[Source, ...] = Field(min_length=1)
    actions: tuple[str, ...] = ()
    sources: tuple[SourceOfficielle, ...] = Field(min_length=1)


@dataclass(frozen=True)
class Morceau:
    """Une section de fiche, prête à être indexée (le texte garde le titre de la fiche)."""

    fiche_id: str
    version: int
    section: str
    texte: str
    types_incident: tuple[IncidentType, ...]


@dataclass(frozen=True)
class Fiche:
    """Une fiche validée et ses morceaux."""

    entete: EnteteFiche
    morceaux: tuple[Morceau, ...]


def _separer(contenu: str) -> tuple[str, str]:
    """L'en-tête YAML (entre deux lignes « --- ») et le corps Markdown."""
    lignes = contenu.splitlines()
    if not lignes or lignes[0].strip() != "---":
        raise FicheInvalide("en-tête YAML absent (la fiche doit commencer par ---)")
    for numero, ligne in enumerate(lignes[1:], start=1):
        if ligne.strip() == "---":
            return "\n".join(lignes[1:numero]), "\n".join(lignes[numero + 1 :])
    raise FicheInvalide("en-tête YAML non fermé (--- manquant)")


def _sections(corps: str) -> dict[str, str]:
    """Le texte de chaque section « ## Titre » du corps."""
    sections: dict[str, list[str]] = {}
    courante: str | None = None
    for ligne in corps.splitlines():
        if ligne.startswith("## "):
            courante = ligne[3:].strip()
            if courante in sections:
                raise FicheInvalide(f"section en double : {courante}")
            sections[courante] = []
        elif courante is not None:
            sections[courante].append(ligne)
    return {titre: "\n".join(texte).strip() for titre, texte in sections.items()}


def lire_fiche(contenu: str, catalogue: CatalogueActions) -> Fiche:
    """Valide une fiche et la découpe en morceaux, ou lève FicheInvalide."""
    texte_entete, corps = _separer(contenu)
    try:
        entete = EnteteFiche.model_validate(yaml.safe_load(texte_entete))
    except (yaml.YAMLError, ValidationError) as erreur:
        raise FicheInvalide(f"en-tête invalide : {erreur}") from None

    inconnues = [a for a in entete.actions if catalogue.trouver(a) is None]
    if inconnues:
        raise FicheInvalide(f"actions absentes du catalogue : {', '.join(inconnues)}")

    sections = _sections(corps)
    if tuple(sections) != SECTIONS:
        raise FicheInvalide(f"sections attendues, dans l'ordre : {', '.join(SECTIONS)}")
    for titre, texte in sections.items():
        if not texte:
            raise FicheInvalide(f"section vide : {titre}")
        if len(texte) > MAX_LONGUEUR_SECTION:
            raise FicheInvalide(f"section trop longue ({len(texte)} caractères) : {titre}")

    morceaux = tuple(
        Morceau(
            fiche_id=entete.id,
            version=entete.version,
            section=titre,
            texte=f"{entete.titre} — {titre}\n{texte}",
            types_incident=entete.types_incident,
        )
        for titre, texte in sections.items()
    )
    return Fiche(entete=entete, morceaux=morceaux)


def charger_fiches(dossier: Path, catalogue: CatalogueActions) -> tuple[Fiche, ...]:
    """Toutes les fiches *.md du dossier ; la première fiche invalide arrête tout."""
    fiches: list[Fiche] = []
    for chemin in sorted(dossier.glob("*.md")):
        try:
            fiches.append(lire_fiche(chemin.read_text(encoding="utf-8"), catalogue))
        except FicheInvalide as erreur:
            raise FicheInvalide(f"{chemin.name} : {erreur}") from None
    ids = [fiche.entete.id for fiche in fiches]
    doublons = sorted({i for i in ids if ids.count(i) > 1})
    if doublons:
        raise FicheInvalide(f"id de fiche en double : {', '.join(doublons)}")
    return tuple(fiches)
