#!/bin/sh
# =============================================================================
# Entree des webhooks de bout en bout, sur de vrais conteneurs jetables :
#
#   make test-webhooks        (ou : sh scripts/test-webhooks.sh intelliops/agents:test)
#
# nginx (infra/webhooks/nginx.conf) -> agent 1 -> verification de la signature.
# Envois signes par scripts/send_webhook.py : prouve aussi que ce script et l'agent
# calculent la meme signature.
# =============================================================================
set -eu

export MSYS_NO_PATHCONV=1
ROOT=$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })
AGENTS=${1:-intelliops/agents:test}
NGINX=$(sed -n "s|^ *image: *\(nginx/nginx-unprivileged[^ ]*\).*|\1|p" "$ROOT/docker-compose.yml" | head -n 1)
[ -n "$NGINX" ] || { echo "Image nginx introuvable dans docker-compose.yml" >&2; exit 1; }
NOM=intelliops-test-webhooks-$$
FIXTURE=/app/tests/extraction/fixtures/gitlab/pipeline_failed.json

nettoyer() {
    docker rm -f "$NOM-refus" "$NOM-prod" "$NOM-dev" "$NOM-agents" >/dev/null 2>&1 || true
    docker network rm "$NOM" >/dev/null 2>&1 || true
}
trap nettoyer EXIT
trap 'exit 1' INT TERM
docker network create "$NOM" >/dev/null

# Fichiers copies (docker cp) et non montes : fonctionne aussi avec un Docker distant (CI)
PRIVEES=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
creer() {   # creer <nom> <WEBHOOK_SOURCES> [option de render.sh]
    docker create --name "$1" --network "$NOM" -e "WEBHOOK_SOURCES=$2" "$NGINX" \
        /bin/sh /etc/nginx/webhooks/render.sh ${3:+"$3"} >/dev/null
    docker cp "$ROOT/infra/webhooks/nginx.conf" "$1:/etc/nginx/conf.d/default.conf" >/dev/null
    docker cp "$ROOT/infra/webhooks" "$1:/etc/nginx/webhooks" >/dev/null
}

echo "== WEBHOOK_SOURCES : valeurs dangereuses refusees"
refuse() {
    creer "$NOM-refus" "$2" --verifier
    if docker start -a "$NOM-refus" >/dev/null 2>&1; then
        echo "ECHEC : accepte alors que $1" >&2; exit 1
    fi
    docker rm -f "$NOM-refus" >/dev/null
    echo "  ok    refuse : $1"
}
refuse "aucune source" " "
refuse "source inconnue" "metrics=any"
refuse "adresses manquantes" "trivy"
refuse "source en double" "gitlab gitlab=any"
refuse "jeton ouvert a tous" "prometheus=any"
refuse "toutes les adresses" "prometheus=0.0.0.0/0"
refuse "injection de configuration" "trivy=1.2.3.4;}"
refuse "adresse impossible" "trivy=999.1.1.1"

# prod : comme en production (GitLab.com, une source a jeton) ; dev : les 9 sources
creer "$NOM-prod" "gitlab prometheus=203.0.113.7"
creer "$NOM-dev" "gitlab=any jenkins=any trivy=any zap=any sonarqube=any prometheus=$PRIVEES docker=$PRIVEES kubernetes=$PRIVEES linux_logs=$PRIVEES"
docker start "$NOM-prod" "$NOM-dev" >/dev/null

docker run -d --name "$NOM-agents" --network "$NOM" --network-alias agents-api "$AGENTS" \
    uvicorn app.main:app --host 0.0.0.0 --port 8080 >/dev/null
docker cp "$ROOT/scripts/send_webhook.py" "$NOM-agents:/tmp/send_webhook.py" >/dev/null
docker cp "$ROOT/scripts/check_webhooks.py" "$NOM-agents:/tmp/check_webhooks.py" >/dev/null
docker cp "$ROOT/scripts/samples" "$NOM-agents:/tmp/samples" >/dev/null

dans_agents() { docker exec -i "$NOM-agents" "$@"; }
dans_agents python - "$FIXTURE" <<'PY'
import base64, json, os, pathlib, sys, time, urllib.request
pathlib.Path("/run/secrets/webhooks").mkdir(parents=True, exist_ok=True)
pathlib.Path("/tmp/secret").write_text("whsec_" + base64.b64encode(os.urandom(32)).decode())
pathlib.Path("/tmp/autre").write_text("whsec_" + base64.b64encode(os.urandom(32)).decode())
pathlib.Path("/tmp/corps.json").write_text(json.dumps(json.load(open(sys.argv[1]))["payload"]))
pathlib.Path("/tmp/gros.json").write_bytes(b" " * (5 * 1024 * 1024 + 1))
for _ in range(60):
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=1)
        break
    except OSError:
        time.sleep(0.5)
else:
    sys.exit("agent 1 ne demarre pas")
PY

# requete <prod|dev> <methode> <chemin> <secret|autre|aucun> <corps> [X-Forwarded-For]
requete() {
    dans_agents python - "http://$NOM-$1:8080$3" "$2" "$4" "$5" "${6:-}" <<'PY'
import sys, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, "/tmp")
from send_webhook import entetes_signes
url, methode, secret, corps, origine = sys.argv[1:]
donnees = Path(f"/tmp/{corps}.json").read_bytes() if methode == "POST" else None
entetes = {"Content-Type": "application/json"}
if secret != "aucun":
    entetes |= entetes_signes(donnees or b"", Path(f"/tmp/{secret}").read_text())
if origine:
    entetes["X-Forwarded-For"] = origine
try:
    print(urllib.request.urlopen(urllib.request.Request(url, donnees, entetes, method=methode), timeout=15).status)
except urllib.error.HTTPError as erreur:
    print(erreur.code)
except (ConnectionError, urllib.error.URLError):
    print("coupe")
PY
}
attendu() {
    description=$1; code=$2; shift 2
    recu=$(requete "$@")
    case " $code " in
        *" $recu "*) echo "  ok    $recu  $description" ;;
        *) echo "ECHEC : $description : $recu au lieu de $code" >&2; exit 1 ;;
    esac
}

echo "== Fermee sans secret"
attendu "source sans fichier secret" 401 dev POST /ingest/gitlab secret corps
dans_agents cp /tmp/secret /run/secrets/webhooks/gitlab

echo "== Signature"
attendu "message signe accepte, sans redemarrage" 200 dev POST /ingest/gitlab secret corps
attendu "message sans signature" 401 dev POST /ingest/gitlab aucun corps
attendu "message signe avec un autre secret" 401 dev POST /ingest/gitlab autre corps

echo "== Rien d'autre n'est ouvert"
attendu "GET refuse" 403 dev GET /ingest/gitlab secret corps
for chemin in / /metrics /health /docs /openapi.json /ingest /ingest/ /ingest/inconnue /ingest/gitlab/ /ingest/gitlab/../../metrics; do
    attendu "$chemin" 404 dev GET "$chemin" aucun corps
done
# nginx peut couper la connexion avant la fin de l'envoi
attendu "corps de plus de 5 Mo" "413 coupe" dev POST /ingest/gitlab secret gros

echo "== Production : adresses de GitLab.com seulement"
attendu "GitLab.com (a travers le proxy HTTPS)" 200 prod POST /ingest/gitlab secret corps 34.74.90.70
attendu "autre adresse, meme avec le bon secret" 403 prod POST /ingest/gitlab secret corps 203.0.113.9
attendu "adresse GitLab inventee par le client" 403 prod POST /ingest/gitlab secret corps "34.74.90.70, 203.0.113.9"
attendu "sans X-Forwarded-For" 403 prod POST /ingest/gitlab secret corps

attendu "source non ouverte" 404 prod POST /ingest/trivy secret corps 34.74.90.70
attendu "prometheus depuis une adresse de GitLab" 403 prod POST /ingest/prometheus secret corps 34.74.90.70
attendu "prometheus depuis son adresse, sans jeton" 401 prod POST /ingest/prometheus aucun corps 203.0.113.7

echo "== Les 9 sources : bon secret accepte, mauvais secret refuse"
# shellcheck disable=SC2016 # lu par le shell du conteneur
dans_agents sh -c 'for s in jenkins sonarqube trivy zap docker kubernetes prometheus linux_logs; do
    python -c "import base64, os; print(\"whsec_\" + base64.b64encode(os.urandom(32)).decode())" > "/run/secrets/webhooks/$s"
done'
dans_agents python /tmp/check_webhooks.py "http://$NOM-dev:8080" /run/secrets/webhooks

echo "== send_webhook.py : ligne de commande"
# shellcheck disable=SC2016 # $(cat) et $1 sont lus par le shell du conteneur
envoyer() { dans_agents sh -c 'WEBHOOK_SECRET=$(cat /tmp/secret) python /tmp/send_webhook.py "$1" /tmp/corps.json' sh "$1"; }
envoyer http://127.0.0.1:8080/ingest/gitlab >/dev/null || { echo "ECHEC : envoi signe refuse" >&2; exit 1; }
echo "  ok    envoi signe accepte"
if envoyer http://example.com/ingest/gitlab 2>/dev/null; then
    echo "ECHEC : http accepte hors de la machine" >&2; exit 1
fi
echo "  ok    http refuse hors de la machine"

echo "== Secret retire : source refermee aussitot"
dans_agents rm /run/secrets/webhooks/gitlab
attendu "apres retrait du fichier" 401 dev POST /ingest/gitlab secret corps

echo
echo "Tous les tests de l'entree des webhooks passent"
