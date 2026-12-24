"""Démonstration de l'Agent 2 avec le LLM : un cas que les règles ne connaissent pas.

Lancer depuis le dossier agents/ :  python -m demo.demo_agent2_llm

Le LLM est celui du .env ou des variables LLM_* du terminal (par exemple Groq).
Les logs du conteneur sont SIMULÉS (aucun connecteur Docker encore) : des données de test,
jamais de vraies données d'entreprise.

Ce qu'on doit voir :
  1. les règles ne reconnaissent pas le cas : route LLM ;
  2. l'incident est grave : la v1 PRÉLIMINAIRE part tout de suite (règles) ;
  3. le LLM demande les logs du conteneur, conclut, le code vérifie : la v2 (LLM) ;
  4. la documentation (RAG) : passages retrouvés avec leur cosinus, ceux que le LLM cite
     (rag_sources) et le bilan (rag_status).

Le RAG lit Qdrant (QDRANT_URL) : depuis ta machine, http://localhost:6333.
Sans RAG : RAG_ACTIVE=false. Qdrant arrêté : l'analyse continue, rag_status UNAVAILABLE."""

import json
import time
from pathlib import Path

from app.actions.chargement import charger_actions
from app.agents.analysis.classification.chargement import charger_classification
from app.agents.analysis.contexte import ContexteAgent2, horloge_utc
from app.agents.analysis.correlation import DepotIncidentsMemoire
from app.agents.analysis.filtrage.chargement import charger_regles
from app.agents.analysis.graphe import construire_graphe
from app.agents.analysis.idempotence import DepotIdempotenceMemoire
from app.agents.analysis.llm.fournisseurs import ConfigurationLLMInvalide
from app.agents.analysis.llm.outils import LecteurSimule
from app.agents.analysis.llm.prompt import identifiant_passage, libelle_passage
from app.agents.analysis.llm.service import LLMService, ResultatLLM, creer_service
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
        incidents=DepotIncidentsMemoire(),
        voisins=construire_voisins(catalogue),
        critiques=frozenset(c.id for c in catalogue.components if c.critical),
        composants={c.id: c for c in catalogue.components},
        classification=charger_classification(),
        actions=charger_actions(),
        horloge=horloge_utc,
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


def garder_resultats(llm: LLMService) -> list[ResultatLLM]:
    """Espion de démo : le graphe ne garde que l'Analyse, on veut aussi voir les passages."""
    resultats: list[ResultatLLM] = []
    analyser = llm.analyser

    def analyser_et_garder(*args, **kwargs) -> ResultatLLM:  # type: ignore[no-untyped-def]
        resultat = analyser(*args, **kwargs)
        resultats.append(resultat)
        return resultat

    llm.analyser = analyser_et_garder  # type: ignore[method-assign]
    return resultats


def afficher_documentation(resultat: ResultatLLM) -> None:
    """Ce que la documentation a donné au LLM : D1, D2... avec leur origine et leur cosinus."""
    if resultat.recherche is None:
        print("RAG désactivé : aucune recherche.")
        return
    print(f"Recherche automatique : {resultat.recherche.statut.value}")
    automatiques = len(resultat.recherche.passages)
    for rang, passage in enumerate(resultat.passages_fournis, start=1):
        origine = "automatique" if rang <= automatiques else "outil du LLM"
        print(
            f"  {identifiant_passage(rang)} [{origine}] cosinus {passage.score:.2f}"
            f"  {libelle_passage(passage)}"
        )
    print(f"Recherches faites par le LLM avec l'outil : {resultat.recherches_outil}")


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
    print(f"LLM : {llm.fournisseur} / {llm.nom_modele}")
    print(f"RAG : {'actif' if config.rag_active else 'désactivé'} ({config.qdrant_url})")
    resultats = garder_resultats(llm)

    print("\n=== 2. TRAITEMENT d'un cas inconnu des règles ===")
    etat = lancer(construire_contexte(llm))

    for cle, titre in (("analyse", "v1 par les règles"), ("analyse_llm", "par le LLM")):
        print(f"\n=== ANALYSE {titre} ===")
        if cle in etat:
            print(etat[cle].model_dump_json(indent=2, exclude_none=True))
        else:
            print("(aucune)")

    print("\n=== DOCUMENTATION (RAG) ===")
    if resultats:
        afficher_documentation(resultats[-1])
        r = resultats[-1]
        print(f"Lectures : {r.lectures}, limite de tours atteinte : {r.limite_atteinte}")
    else:
        print("(le LLM n'a pas été appelé)")
    if "analyse_llm" in etat:
        analyse = etat["analyse_llm"]
        print(f"rag_status = {analyse.rag_status.value}")
        for source in analyse.rag_sources:
            passage = f"{source.document} v{source.document_version} · {source.section}"
            print(f"  citée : {passage} (cosinus {source.score:.2f})")


if __name__ == "__main__":
    main()
