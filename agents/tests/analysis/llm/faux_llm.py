"""Faux LLM pour les tests : des réponses écrites à l'avance, aucun appel réseau."""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable, RunnableLambda


class FauxModele(GenericFakeChatModel):
    """Le faux modèle de LangChain, qui accepte en plus des outils (bind_tools)."""

    def bind_tools(  # type: ignore[override]
        self, tools: Sequence[Any], *, tool_choice: str | None = None, **kwargs: Any
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self

    def with_structured_output(  # type: ignore[override]
        self, schema: Any, **kwargs: Any
    ) -> Runnable[LanguageModelInput, Any]:
        """Comme le vrai : rend le JSON de la réponse, ou lève ValueError s'il est illisible."""
        return self | RunnableLambda(lambda message: json.loads(message.content))


def faux_modele(*reponses: AIMessage) -> FauxModele:
    """Un faux LLM qui rend ces réponses, dans l'ordre."""
    return FauxModele(messages=iter(reponses))


def demande_outil(*noms: str) -> AIMessage:
    """Une réponse du modèle qui demande ces outils."""
    return AIMessage(
        content="",
        tool_calls=[{"name": nom, "args": {}, "id": f"appel-{i}"} for i, nom in enumerate(noms)],
    )


class ModeleEnPanne(FauxModele):
    """Un faux LLM injoignable : chaque appel échoue, comme un réseau coupé."""

    def invoke(self, *args: Any, **kwargs: Any) -> AIMessage:
        raise ConnectionError("fournisseur injoignable")
