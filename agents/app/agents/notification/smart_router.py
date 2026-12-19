"""Routage intelligent des notifications de l'Agent 3."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


class RecommendedActionView(Protocol):
    """Interface minimale d'une action recommandée."""

    @property
    def target(self) -> object: ...


class RoutingAnalysisView(Protocol):
    """Interface minimale de l'analyse utilisée par le routage."""

    @property
    def incident_id(self) -> UUID: ...

    @property
    def type(self) -> object: ...

    @property
    def environment(self) -> object: ...

    @property
    def components(self) -> Sequence[object]: ...

    @property
    def recommended_action(self) -> RecommendedActionView | None: ...


@dataclass(frozen=True)
class RecipientProfile:
    """Profil d'un destinataire fourni par l'annuaire externe."""

    identifier: str
    skills: frozenset[str]


@dataclass(frozen=True)
class RoutingCandidate:
    """Destinataire proposé avec son score et ses justifications."""

    recipient_id: str
    score: float
    matched_skills: tuple[str, ...]


@dataclass(frozen=True)
class RoutingProposal:
    """Proposition de routage à confirmer avant tout envoi."""

    incident_id: str
    candidates: tuple[RoutingCandidate, ...]


class SmartNotificationRouter:
    """Classe les destinataires selon les compétences requises."""

    def __init__(self, skill_rules: dict[str, set[str]]) -> None:
        self.skill_rules = {
            self._normalize(signal): {
                self._normalize(skill) for skill in skills
            }
            for signal, skills in skill_rules.items()
        }

    @staticmethod
    def _normalize(value: object) -> str:
        raw = getattr(value, "value", value)
        return re.sub(r"\s+", "_", str(raw).strip().lower())

    def _get_required_skills(
        self,
        analysis: RoutingAnalysisView,
    ) -> set[str]:
        """Déduit les compétences à partir de règles configurées."""

        signals = {
            self._normalize(analysis.type),
            self._normalize(analysis.environment),
            *(self._normalize(component) for component in analysis.components),
        }

        if analysis.recommended_action is not None:
            signals.add(
                self._normalize(analysis.recommended_action.target)
            )

        required: set[str] = set()

        for signal in signals:
            required.update(self.skill_rules.get(signal, set()))

        return required

    def propose(
        self,
        analysis: RoutingAnalysisView,
        recipients: list[RecipientProfile],
    ) -> RoutingProposal:
        """Classe les destinataires sans déclencher aucun envoi."""

        identifiers = [recipient.identifier for recipient in recipients]

        if len(identifiers) != len(set(identifiers)):
            raise ValueError(
                "Les identifiants des destinataires doivent être uniques."
            )

        required = self._get_required_skills(analysis)
        candidates: list[RoutingCandidate] = []

        if not required:
            return RoutingProposal(
                incident_id=str(analysis.incident_id),
                candidates=(),
            )

        for recipient in recipients:
            skills = {
                self._normalize(skill) for skill in recipient.skills
            }
            matched = tuple(sorted(required.intersection(skills)))

            if matched:
                score = len(matched) / len(required) * 100
                candidates.append(
                    RoutingCandidate(
                        recipient_id=recipient.identifier,
                        score=round(score, 2),
                        matched_skills=matched,
                    )
                )

        candidates.sort(
            key=lambda candidate: (-candidate.score, candidate.recipient_id)
        )

        return RoutingProposal(
            incident_id=str(analysis.incident_id),
            candidates=tuple(candidates),
        )

    @staticmethod
    def confirm(
        proposal: RoutingProposal,
        selected_ids: list[str],
    ) -> tuple[str, ...]:
        """Valide uniquement des destinataires proposés explicitement."""

        if not selected_ids:
            raise ValueError(
                "Au moins un destinataire doit être sélectionné."
            )

        if len(selected_ids) != len(set(selected_ids)):
            raise ValueError(
                "Un destinataire ne peut pas être sélectionné deux fois."
            )

        proposed_ids = {
            candidate.recipient_id for candidate in proposal.candidates
        }

        if not set(selected_ids).issubset(proposed_ids):
            raise ValueError(
                "Un destinataire sélectionné ne figure pas dans la proposition."
            )

        return tuple(selected_ids)