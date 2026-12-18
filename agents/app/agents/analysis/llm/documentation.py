"""Le lien entre le RAG et le LLM : la question de recherche, construite à partir du dossier.

La question part du dossier, déjà masqué : jamais de l'événement brut.
"""

from .dossier import Dossier


def question_recherche(dossier: Dossier) -> str:
    """La source et le message : là où sont les mots que les fiches contiennent.

    Ni le composant (nos fiches sont génériques, elles ne citent pas nos services),
    ni le type d'incident (il sert déjà de filtre), ni la criticité (elle ne dit pas
    quelle documentation chercher).
    """
    source = dossier.source.lower().replace("_", " ")  # LINUX_LOGS → « linux logs »
    message = " ".join(dossier.message.split())  # retours à la ligne et espaces multiples
    return f"{source}: {message}"
