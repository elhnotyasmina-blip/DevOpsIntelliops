#!/usr/bin/env bash
# Verifie le decoupage Compose par VM (base + prod + docker-compose.vm-<role>.yml).
#   (a) chaque VM lance exactement les services attendus
#   (b) chaque service de la base est sur une seule VM (sauf services communs)
#   (c) aucun port publie sur 0.0.0.0, sauf les exceptions
#   (d) aucune dependance (depends_on) entre services de la meme VM n'est perdue
# Chaque VM est testee avec et sans le profil "llm" : le resultat doit etre le meme.
# Aucun conteneur lance : uniquement "docker compose config", avec un .env factice.
# Usage : scripts/verifier-compose-vm.sh   (depuis n'importe quel dossier du depot)
set -Eeuo pipefail
trap 'echo "ECHEC : erreur ligne $LINENO (voir le message ci-dessus)" >&2' ERR

# docker compose doit vraiment repondre. Sous Windows, le "bash" de PowerShell est
# celui de WSL : sans integration Docker, "docker" affiche un message et ne fait rien.
if ! docker compose version --short 2>/dev/null | grep -qE '^v?[0-9]+\.'; then
  echo "ECHEC : 'docker compose' introuvable dans ce shell (sous Windows : lancer avec Git Bash)" >&2
  exit 2
fi

RACINE="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# .env factice : une valeur bidon pour chaque variable obligatoire (${NOM:?...})
# ou sans valeur par defaut (${NOM}).
# Le vrai .env n'est jamais lu : le dossier de projet est le dossier temporaire.
{
  grep -ohE '\$\{[A-Z0-9_]+(:\?|\})' "$RACINE"/docker-compose.yml "$RACINE"/docker-compose.prod.yml \
    "$RACINE"/docker-compose.vm-*.yml | sed -E 's/^\$\{//; s/(:\?|\})$//' | sort -u | sed 's/$/=factice/'
  echo "BIND_IP=10.0.0.10"
} > "$TMP/.env"

compose() {
  env -u COMPOSE_PROFILES -u COMPOSE_FILE -u COMPOSE_PROJECT_NAME \
    docker compose --project-directory "$TMP" --env-file "$TMP/.env" \
    -f "$RACINE/docker-compose.yml" -f "$RACINE/docker-compose.prod.yml" "$@"
}

# Tous les services, profils compris
compose --profile '*' config --format json > "$TMP/tous.json"

for vm in app data llm monitoring; do
  compose -f "$RACINE/docker-compose.vm-$vm.yml" config --format json > "$TMP/vm-$vm.json"
  compose -f "$RACINE/docker-compose.vm-$vm.yml" --profile llm config --format json > "$TMP/vm-$vm-llm.json"
done

"$PYTHON" - "$TMP" <<'PY'
import json, pathlib, sys

tmp = pathlib.Path(sys.argv[1])

# Contrat : services attendus par VM (a modifier ici quand on deplace un service)
ATTENDU = {
    "app": {"frontend", "backend-migrate", "backend", "backend-internal", "backend-worker",
            "backend-scheduler", "agents-api", "agents-worker",
            "keycloak", "keycloak-db"},  # Keycloak : provisoire, a confirmer par l'equipe
    "data": {"postgres", "qdrant"},
    "llm": {"ollama"},
    "monitoring": {"prometheus", "grafana"},
}
COMMUNS: set[str] = set()                 # services presents sur toutes les VM (aucun pour l'instant)
PUBLICS = {("app", "frontend")}           # seuls ports autorises sans IP privee

erreurs = []
base = json.loads((tmp / "tous.json").read_text())["services"]
tous = set(base)
vus: dict[str, list[str]] = {}

for vm, attendu in ATTENDU.items():
    services = json.loads((tmp / f"vm-{vm}.json").read_text())["services"]
    avec_llm = set(json.loads((tmp / f"vm-{vm}-llm.json").read_text())["services"])
    reel = set(services)
    if reel != attendu:
        erreurs.append(f"vm-{vm} : en trop {sorted(reel - attendu)}, manquants {sorted(attendu - reel)}")
    if avec_llm != reel:
        erreurs.append(f"vm-{vm} : le profil llm change les services {sorted(avec_llm ^ reel)}")
    for nom, svc in services.items():
        # (d) dependances de la base vers la meme VM : toutes doivent rester
        voulues = {d for d in (base[nom].get("depends_on") or {}) if d in attendu}
        gardees = set(svc.get("depends_on") or {})
        if gardees != voulues:
            erreurs.append(f"vm-{vm} : {nom} depend de {sorted(gardees)}, attendu {sorted(voulues)}")
        vus.setdefault(nom, []).append(vm)
        for port in svc.get("ports", []):
            if not port.get("host_ip") and (vm, nom) not in PUBLICS:
                erreurs.append(f"vm-{vm} : {nom} publie le port {port.get('published')} sur toutes les interfaces")

for nom in sorted(tous - COMMUNS):
    if len(vus.get(nom, [])) != 1:
        erreurs.append(f"{nom} : present sur {vus.get(nom, [])} (attendu : une seule VM)")

if erreurs:
    print("ECHEC")
    print("\n".join(f"  - {e}" for e in erreurs))
    sys.exit(1)
print(f"OK : {len(tous)} services, chacun sur une seule VM ; dependances locales gardees ; "
      f"profil llm sans effet hors vm-llm ; seuls ports publics : {sorted(PUBLICS)}")
PY
