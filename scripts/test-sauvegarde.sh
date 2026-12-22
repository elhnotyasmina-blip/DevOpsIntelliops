#!/bin/sh
# Sauvegardes PostgreSQL (pgBackRest, docs/architecture/sauvegardes.md) sur une installation
# jetable : vraie image, vrai PostgreSQL, depot local a la place du stockage S3.
#   1. premiere installation : sauvegarde complete + test de restauration automatiques
#   2. retour a la derniere minute : des lignes ajoutees APRES la sauvegarde sont retrouvees
#      (journaux de modifications envoyes au fil de l'eau)
#   3. sinistre (base effacee) et erreur humaine (retour a l'heure d'avant l'erreur) :
#      procedures du guide
#   4. sabotages : journal d'audit modifie, mauvaise cle de chiffrement -> detectes
# Sans dossier partage avec la machine (docker cp) : fonctionne en CI (Docker-in-Docker).
# Usage : sh scripts/test-sauvegarde.sh [image]   (sans image : construite ici)
#         GARDER=1 : conteneurs et volumes gardes apres le test (pour chercher une panne)
set -eu
cd "$(dirname "$0")/.."
IMAGE=${1:-}
if [ -z "$IMAGE" ]; then
    IMAGE=intelliops/postgres:test
    docker build --target production -t "$IMAGE" infra/postgres
fi
P=test-sauvegarde-$$

nettoyer() {
    docker rm -f "$P-pg" "$P-sv" >/dev/null 2>&1 || true
    docker volume rm "$P-donnees" "$P-socket" "$P-depot" "$P-restauration" "$P-secrets" >/dev/null 2>&1 || true
    docker network rm "$P" >/dev/null 2>&1 || true
}
[ -n "${GARDER:-}" ] || trap nettoyer EXIT

echec() {
    echo "ECHEC : $*" >&2
    echo "--- journaux de postgres-sauvegarde" >&2
    docker logs --tail 40 "$P-sv" >&2 2>&1 || true
    exit 1
}

# Memes reglages que docker-compose.prod.yml, sauf le depot (dossier au lieu de S3)
ENV="-e PGBACKREST_STANZA=intelliops -e PGBACKREST_PG1_PATH=/var/lib/postgresql/data
    -e PGBACKREST_PG1_USER=intelliops -e PGBACKREST_REPO1_TYPE=posix -e PGBACKREST_REPO1_PATH=/depot
    -e PGBACKREST_REPO1_CIPHER_TYPE=aes-256-cbc -e PGBACKREST_COMPRESS_TYPE=zst
    -e PGBACKREST_REPO1_RETENTION_FULL_TYPE=time -e PGBACKREST_REPO1_RETENTION_FULL=30
    -e PGBACKREST_CONFIG_INCLUDE_PATH=/run/secrets/sauvegarde
    -e PGBACKREST_LOG_LEVEL_FILE=off -e PGBACKREST_LOCK_PATH=/tmp/pgbackrest -e PGBACKREST_START_FAST=y"

docker network create --internal "$P" >/dev/null
for v in donnees socket depot restauration secrets; do docker volume create "$P-$v" >/dev/null; done
# Cle de chiffrement dans un volume (comme secrets/sauvegarde/ : utilisateur 70, chmod 400)
docker run --rm --user 0 -v "$P-secrets:/s" --entrypoint sh "$IMAGE" -c \
    'printf "[global]\nrepo1-cipher-pass=cle-de-test-%s\n" "$$" > /s/secrets.conf
    chown -R 70:70 /s && chmod 500 /s && chmod 400 /s/secrets.conf' 
# Depot local : a l'utilisateur postgres (70), comme le serait l'acces au stockage
docker run --rm --user 0 -v "$P-depot:/depot" --entrypoint chown "$IMAGE" 70:70 /depot

echo "== PostgreSQL avec envoi continu des journaux de modifications"
# shellcheck disable=SC2086
docker create --name "$P-pg" --network "$P" $ENV \
    -e POSTGRES_USER=intelliops -e POSTGRES_PASSWORD=test -e POSTGRES_DB=intelliops \
    -e BACKEND_DB_PASSWORD=test -e AGENTS_DB_PASSWORD=test \
    -v "$P-donnees:/var/lib/postgresql/data" -v "$P-socket:/var/run/postgresql" -v "$P-depot:/depot" \
    -v "$P-secrets:/run/secrets/sauvegarde:ro" "$IMAGE" postgres -c archive_mode=on -c "archive_command=pgbackrest archive-push %p" \
    -c archive_timeout=60 >/dev/null
docker cp infra/postgres/init/. "$P-pg:/docker-entrypoint-initdb.d/"
docker start "$P-pg" >/dev/null
i=0
until docker exec "$P-pg" pg_isready -q -U intelliops -d intelliops 2>/dev/null \
    && docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c 'SELECT 1 FROM audit.audit_logs LIMIT 0' >/dev/null 2>&1; do
    i=$((i + 1)); [ "$i" -lt 60 ] || echec "PostgreSQL ne demarre pas"; sleep 2
done
docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops \
    -c "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_AVANT')" >/dev/null

echo "== postgres-sauvegarde : premiere sauvegarde et premier test, sans intervention"
# shellcheck disable=SC2086
docker create --name "$P-sv" --network "$P" $ENV -e SAUVEGARDE_BASE=intelliops \
    --user 70 --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    -v "$P-donnees:/var/lib/postgresql/data:ro" -v "$P-socket:/var/run/postgresql" \
    -v "$P-depot:/depot" -v "$P-restauration:/restauration" -v "$P-secrets:/run/secrets/sauvegarde:ro" \
    "$IMAGE" sauvegarde-service >/dev/null
docker start "$P-sv" >/dev/null

mesure() { # nom -> valeur (vide si absente)
    docker exec "$P-sv" wget -qO- http://127.0.0.1:9854/metrics 2>/dev/null | awk -v n="$1" '$1==n{print $2}'
}
i=0
until [ "$(mesure intelliops_restore_test_success)" = 1 ]; do
    i=$((i + 1)); [ "$i" -lt 90 ] || echec "pas de premier test de restauration reussi en 3 minutes"; sleep 2
done
[ "$(mesure intelliops_backup_count)" -ge 1 ] || echec "aucune sauvegarde dans le depot"
[ "$(mesure intelliops_backup_repository_ok)" = 1 ] || echec "depot signale en mauvais etat"
[ "$(mesure intelliops_backup_last_full_timestamp_seconds)" -gt 0 ] || echec "pas de sauvegarde complete"
[ "$(mesure intelliops_backup_last_attempt_success)" = 1 ] || echec "derniere sauvegarde signalee en echec"
[ "$(mesure intelliops_restore_test_audit_rows)" = 1 ] || echec "ligne d'audit absente de la base restauree"
echo "  ok    sauvegarde complete, test de restauration reussi, mesures publiees"
docker exec "$P-sv" sh -c 'touch /var/lib/postgresql/data/x' 2>/dev/null \
    && echec "postgres-sauvegarde peut ecrire dans les donnees de PostgreSQL"
echo "  ok    donnees de PostgreSQL en lecture seule pour postgres-sauvegarde"

echo "== Retour a la derniere minute : lignes ajoutees apres la sauvegarde"
docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c "INSERT INTO audit.audit_logs (actor_type, action)
    SELECT 'SYSTEM', 'TEST_APRES' FROM generate_series(1, 3)" >/dev/null
docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c 'SELECT pg_switch_wal()' >/dev/null
i=0
until [ "$(docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c \
    "SELECT last_archived_wal >= pg_walfile_name(pg_current_wal_lsn() - 1) FROM pg_stat_archiver")" = t ]; do
    i=$((i + 1)); [ "$i" -lt 30 ] || echec "journal de modifications jamais envoye au depot"; sleep 2
done
docker exec "$P-sv" sauvegarde-service tester >/dev/null || echec "test de restauration en echec"
[ "$(mesure intelliops_restore_test_audit_rows)" = 4 ] \
    || echec "base restauree sans les lignes ajoutees apres la sauvegarde ($(mesure intelliops_restore_test_audit_rows) lignes au lieu de 4)"
[ "$(mesure intelliops_backup_wal_last_archived_timestamp_seconds)" -gt 0 ] || echec "envoi des journaux non mesure"
echo "  ok    4 lignes retrouvees, dont 3 ajoutees apres la sauvegarde"
docker exec "$P-sv" sauvegarde-service sauvegarder diff >/dev/null || echec "sauvegarde differentielle"
[ "$(mesure intelliops_backup_count)" -ge 2 ] || echec "sauvegarde differentielle absente du depot"
echo "  ok    sauvegarde differentielle"

echo "== Sinistre : base effacee, restauree par la procedure du guide (docs/architecture/sauvegardes.md)"
docker stop "$P-pg" >/dev/null
docker run --rm --user 0 -v "$P-donnees:/d" --entrypoint find "$IMAGE" /d -mindepth 1 -delete
# shellcheck disable=SC2086
docker run --rm --user 70 --network "$P" $ENV -v "$P-donnees:/var/lib/postgresql/data" -v "$P-depot:/depot" \
    -v "$P-secrets:/run/secrets/sauvegarde:ro" "$IMAGE" pgbackrest restore >/dev/null \
    || echec "restauration de la base effacee"
docker start "$P-pg" >/dev/null
i=0
until [ "$(docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c 'SELECT pg_is_in_recovery()' 2>/dev/null)" = f ]; do
    i=$((i + 1)); [ "$i" -lt 60 ] || echec "base restauree jamais remise en service"; sleep 2
done
[ "$(docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c 'SELECT count(*) FROM audit.audit_logs')" = 4 ] \
    || echec "base restauree incomplete"
[ "$(docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c 'SELECT count(*) FROM audit.verify_chain()')" = 0 ] \
    || echec "journal d'audit de la base restauree altere"
docker exec "$P-sv" sauvegarde-service sauvegarder full >/dev/null || echec "sauvegarde apres la restauration"
echo "  ok    4 lignes et chaine d'audit intacte apres le sinistre ; sauvegardes reprises"

echo "== Erreur humaine : retour a l'heure precise d'avant l'erreur (procedure du guide)"
sql() { docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c "$1"; }
sql "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_A_GARDER')" >/dev/null
sleep 2
avant=$(sql "SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'")
sleep 2
sql "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_ERREUR')" >/dev/null
sql 'SELECT pg_switch_wal()' >/dev/null
i=0
until [ "$(sql "SELECT last_archived_wal >= pg_walfile_name(pg_current_wal_lsn() - 1) FROM pg_stat_archiver")" = t ]; do
    i=$((i + 1)); [ "$i" -lt 30 ] || echec "journal de modifications jamais envoye au depot"; sleep 2
done
docker stop "$P-pg" >/dev/null
# shellcheck disable=SC2086
docker run --rm --user 70 --network "$P" $ENV -v "$P-donnees:/var/lib/postgresql/data" -v "$P-depot:/depot" \
    -v "$P-secrets:/run/secrets/sauvegarde:ro" "$IMAGE" \
    pgbackrest restore --delta --type=time "--target=$avant" --target-action=promote >/dev/null \
    || echec "restauration a l'heure precise"
docker start "$P-pg" >/dev/null
i=0
until [ "$(sql 'SELECT pg_is_in_recovery()' 2>/dev/null)" = f ]; do
    i=$((i + 1)); [ "$i" -lt 60 ] || echec "base restauree jamais remise en service"; sleep 2
done
[ "$(sql "SELECT count(*) FROM audit.audit_logs WHERE action = 'TEST_A_GARDER'")" = 1 ] || echec "ligne d'avant l'erreur perdue"
[ "$(sql "SELECT count(*) FROM audit.audit_logs WHERE action = 'TEST_ERREUR'")" = 0 ] || echec "erreur toujours presente"
docker exec "$P-sv" sauvegarde-service sauvegarder full >/dev/null || echec "sauvegarde apres la restauration"
echo "  ok    base remise a $avant : avant l'erreur, sans elle ; sauvegardes reprises"

echo "== Sabotage : depot illisible sans la bonne cle de chiffrement"
# pgBackRest ne s'arrete pas en erreur : il note l'etat du depot (0 = sain, 99 = illisible)
etat=$(docker exec "$P-sv" sh -c 'mkdir -p /tmp/faux && printf "[global]\nrepo1-cipher-pass=mauvaise\n" > /tmp/faux/secrets.conf
    PGBACKREST_CONFIG_INCLUDE_PATH=/tmp/faux pgbackrest info --output=json | jq ".[0].status.code"' 2>/dev/null || echo erreur)
[ "$etat" = 0 ] && echec "depot lu avec une mauvaise cle"
docker exec "$P-sv" sh -c 'grep -rq TEST_AVANT /depot' && echec "contenu de la base lisible en clair dans le depot"
echo "  ok    mauvaise cle refusee, rien de lisible en clair dans le depot"

echo "== Sabotage : journal d'audit modifie puis sauvegarde"
docker exec "$P-pg" psql -XAtq -U intelliops -d intelliops -c "BEGIN;
    ALTER TABLE audit.audit_logs DISABLE TRIGGER USER;
    UPDATE audit.audit_logs SET action = 'MODIFIE' WHERE action = 'TEST_AVANT';
    ALTER TABLE audit.audit_logs ENABLE TRIGGER USER; COMMIT; SELECT pg_switch_wal()" >/dev/null
sleep 5
docker exec "$P-sv" sauvegarde-service tester >/dev/null 2>&1 && echec "journal d'audit modifie non detecte"
[ "$(mesure intelliops_restore_test_success)" = 0 ] || echec "echec du test non publie (alerte impossible)"
echo "  ok    journal modifie detecte, intelliops_restore_test_success = 0"

echo "TOUT EST OK"
