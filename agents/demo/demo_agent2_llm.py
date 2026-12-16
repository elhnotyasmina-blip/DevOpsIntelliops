"""Démonstration de l'Agent 2 avec le LLM : un cas que les règles ne connaissent pas.

Lancer depuis le dossier agents/ :  python -m demo.demo_agent2_llm

Le LLM est celui du .env ou des variables LLM_* du terminal (par exemple Groq).
Les logs du conteneur sont SIMULÉS (aucun connecteur Docker encore) : des données de test,
jamais de vraies données d'entreprise.

Ce qu'on doit voir :
  1. les règles ne reconnaissent pas le cas : route LLM ;
  2. l'incident est grave : la v1 PRÉLIMINAIRE part tout de suite (règles) ;
  3. le LLM demande les logs du conteneur, conclut, le code vérifie : la v2 (LLM).
"""

import json
import time
from datetime import UTC, date, datetime
from pathlib import Path

from app.actions.chargement import charger_actions
from app.agents.analysis.classification.chargement import charger_classification
from app.agents.analysis.contexte import ContexteAgent2
from app.agents.analysis.correlation import DepotIncidentsMemoire
from app.agents.analysis.filtrage.chargement import charger_regles
from app.agents.analysis.graphe import construire_graphe
from app.agents.analysis.idempotence import DepotIdempotenceMemoire
from app.agents.analysis.llm.fournisseurs import ConfigurationLLMInvalide
from app.agents.analysis.llm.outils import LecteurSimule
from app.agents.analysis.llm.service import LLMService, creer_service
from app.catalogue.chargement import charger_catalogue
from app.catalogue.graphe import construire_voisins
from app.config import Settings
from app.contracts.validation import valider_evenement

# Logs simulés du conteneur backend (ce que renverrait un futur connecteur Docker)
LOGS_SIMULES = {
    "get_container_logs": (
        "[2026-12-16 09:37:12] production.ERROR: Allowed memory size of 134217728 bytes "
        "exhausted (tried to allocate 20480 bytes) in /var/www/app/Modules/Incidents/"
        "Http/Controllers/IncidentController.php on line 88\n"
        "[2026-12-16 09:37:12] php-fpm: child 41 exited on signal 9 (SIGKILL)\n"
        "[2026-12-16 09:37:13] nginx: upstream prematurely closed connection while reading "
        'response header from upstream, request: "GET /api/incidents?per_page=5000"\n'
        '[2026-12-16 09:37:13] nginx: "GET /api/health" 502'
    )
}


def construire_contexte(llm: LLMService | None) -> ContexteAgent2:
    """Ce que le worker charge une fois au démarrage, plus le LLM."""
    catalogue = charger_catalogue()
    return ContexteAgent2(
        regles=charger_regles(),
        deja_vus=DepotIdempotenceMemoire(),
        aujourd_hui=date.today(),
        incidents=DepotIncidentsMemoire(),
        voisins=construire_voisins(catalogue),
        critiques=frozenset(c.id for c in catalogue.components if c.critical),
        composants={c.id: c for c in catalogue.components},
        classification=charger_classification(),
        actions=charger_actions(),
        maintenant=datetime.now(UTC),
        llm=llm,
    )


def lancer(contexte: ContexteAgent2) -> dict:
    """Lance le vrai sous-graphe sur l'événement de démo et affiche chaque nœud."""
    fichier = Path(__file__).parent / "evenement_backend_panne.json"
    evenement = valider_evenement(json.loads(fichier.read_text(encoding="utf-8")))
    print(f"Événement : {evenement.event_type} sur {evenement.component} ({evenement.environment})")

    etat: dict = {}
    debut = time.perf_counter()
    for etape in construire_graphe().stream(
        {"evenement": evenement}, context=contexte, stream_mode="updates"
    ):
        for noeud, ecrit in etape.items():
            ecrit = ecrit or {}
            etat.update(ecrit)
            cles = [cle for cle in ecrit if cle not in ("analyse", "analyse_llm")]
            print(f"  [{noeud}] {', '.join(cles) or 'analyse écrite' if ecrit else '(rien écrit)'}")
    print(f"Durée totale : {time.perf_counter() - debut:.1f} s")
    return etat


def main() -> None:
    print("\n=== 1. DÉMARRAGE : le worker prépare le LLM à partir de la configuration ===")
    config = Settings()
    contexte = construire_contexte(None)
    try:
        llm = creer_service(
            config,
            contexte.actions,
            frozenset(contexte.composants),
            LecteurSimule(LOGS_SIMULES),
        )
    except ConfigurationLLMInvalide as erreur:
        print(f"LLM non configuré : {erreur}")
        return
    print(f"LLM : {config.llm_provider} / {config.llm_model}")

    print("\n=== 2. TRAITEMENT d'un cas inconnu des règles ===")
    etat = lancer(construire_contexte(llm))

    for cle, titre in (("analyse", "v1 par les règles"), ("analyse_llm", "par le LLM")):
        print(f"\n=== ANALYSE {titre} ===")
        if cle in etat:
            print(etat[cle].model_dump_json(indent=2, exclude_none=True))
        else:
            print("(aucune)")


if __name__ == "__main__":
    main()
