"""Faux encodeur pour les tests du RAG : vecteurs déterministes, aucun modèle chargé."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.agents.analysis.rag.encodeurs import Encodage, VecteurCreux


def _nombre(mot: str) -> int:
    """Un numéro stable par mot (comme BM25, qui numérote les mots par hachage)."""
    return int(hashlib.sha256(mot.encode("utf-8")).hexdigest()[:6], 16)


@dataclass
class FauxEncodeur:
    """Respecte le contrat Encodeur ; garde les textes reçus pour les vérifier."""

    nom: str = "faux/encodeur"
    dimension: int = 4
    lots: list[list[str]] = field(default_factory=list)  # un lot par appel à documents
    questions: list[str] = field(default_factory=list)

    def _encoder(self, texte: str) -> Encodage:
        empreinte = hashlib.sha256(texte.encode("utf-8")).digest()
        dense = tuple(octet / 255 for octet in empreinte[: self.dimension])
        mots = sorted({_nombre(mot) for mot in texte.lower().split()})
        return Encodage(
            dense=dense,
            creux=VecteurCreux(indices=tuple(mots), valeurs=tuple(1.0 for _ in mots)),
        )

    def documents(self, textes: Sequence[str]) -> list[Encodage]:
        self.lots.append(list(textes))
        return [self._encoder(t) for t in textes]

    def question(self, texte: str) -> Encodage:
        self.questions.append(texte)
        return self._encoder(texte)
