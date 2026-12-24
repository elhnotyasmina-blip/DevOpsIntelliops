"""Tests de l'appel final (conclusion en JSON, une reprise au plus)."""

import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.analysis.llm.conclusion import ECHEC_JSON, conclure

from .faux_llm import faux_modele

CONVERSATION = [SystemMessage("règles"), HumanMessage("<incident>...</incident>")]
SCHEMA = {"title": "diagnostic", "type": "object"}
REPONSE_VALIDE = AIMessage(
    json.dumps(
        {
            "cause_probable": "DATABASE_URL pointe vers localhost.",
            "preuves": ["connection refused localhost:5432"],
            "sources": [],
            "action_recommandee": "aucune",
            "justification_action": None,
            "action_hors_catalogue": None,
        }
    )
)


def test_conclusion_conforme_du_premier_coup() -> None:
    conclusion = conclure(faux_modele(REPONSE_VALIDE), CONVERSATION, SCHEMA)

    assert conclusion.diagnostic is not None
    assert conclusion.diagnostic.cause_probable == "DATABASE_URL pointe vers localhost."
    assert conclusion.tentatives == 1
    assert conclusion.echec is None


def test_une_reprise_apres_un_json_illisible() -> None:
    modele = faux_modele(AIMessage("ceci n'est pas du JSON"), REPONSE_VALIDE)

    conclusion = conclure(modele, CONVERSATION, SCHEMA)

    assert conclusion.diagnostic is not None
    assert conclusion.tentatives == 2


def test_une_reprise_apres_un_champ_manquant() -> None:
    modele = faux_modele(AIMessage('{"cause_probable": "x"}'), REPONSE_VALIDE)

    conclusion = conclure(modele, CONVERSATION, SCHEMA)

    assert conclusion.diagnostic is not None
    assert conclusion.tentatives == 2


def test_deux_echecs_pas_de_troisieme_essai() -> None:
    modele = faux_modele(AIMessage("faux"), AIMessage("encore faux"))

    conclusion = conclure(modele, CONVERSATION, SCHEMA)

    assert conclusion.diagnostic is None
    assert conclusion.tentatives == 2
    assert conclusion.echec == ECHEC_JSON
