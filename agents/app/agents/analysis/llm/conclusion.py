"""L'appel final : la conclusion du LLM, en JSON conforme au schéma, sans outils.

Une seule reprise si la réponse n'est pas conforme : au-delà, l'analyse échoue et le nœud
se replie sur les règles. Les erreurs du fournisseur (réseau, délai) ne sont pas reprises
ici : la bibliothèque du fournisseur réessaie déjà, puis le nœud décide.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_openai import ChatOpenAI

from .schema import DiagnosticLLM

DEMANDE_CONCLUSION = "Conclus maintenant, en JSON conforme au schéma."
DEMANDE_CORRECTION = (
    "Ta réponse n'était pas conforme au schéma. Réponds uniquement en JSON conforme."
)
MAX_TENTATIVES = 2  # la première, plus une seule reprise
ECHEC_JSON = "json_invalide"


@dataclass(frozen=True)
class Conclusion:
    """Le diagnostic obtenu, ou None, et ce qu'il a coûté."""

    diagnostic: DiagnosticLLM | None
    tentatives: int
    echec: str | None  # code court, jamais le texte du modèle


def conclure(
    modele: BaseChatModel, conversation: Sequence[BaseMessage], schema: dict[str, Any]
) -> Conclusion:
    """Demande la conclusion avec le schéma ; une reprise au plus si elle n'est pas conforme."""
    # Mode strict seulement pour les API compatibles OpenAI (Ollama ne le connaît pas)
    options = {"strict": True} if isinstance(modele, ChatOpenAI) else {}
    structure = modele.with_structured_output(schema, method="json_schema", **options)
    messages = [*conversation, HumanMessage(DEMANDE_CONCLUSION)]

    for tentative in range(1, MAX_TENTATIVES + 1):
        try:
            brut = structure.invoke(messages)
            return Conclusion(DiagnosticLLM.model_validate(brut), tentative, None)
        except ValueError:  # JSON illisible ou non conforme (ValidationError en hérite)
            messages = [*messages, HumanMessage(DEMANDE_CORRECTION)]

    return Conclusion(None, MAX_TENTATIVES, ECHEC_JSON)
