#!/bin/sh
# =============================================================================
# Tests du journal d'audit (infra/postgres/init/02-audit.sql), sur un VRAI PostgreSQL.
#
# Execute DANS un conteneur postgres jetable, deja initialise par infra/postgres/init
# (lance par scripts/test-db.sh : "make test-db", et en CI). Jamais sur une vraie base :
# le test 9 desactive un trigger (dans une transaction annulee) pour simuler une fraude.
#
# Connexions locales sans mot de passe (configuration par defaut de l'image postgres).
# =============================================================================
set -eu

DB="${POSTGRES_DB:?POSTGRES_DB manquant}"
ADMIN="${POSTGRES_USER:?POSTGRES_USER manquant}"
failures=0

# Resultat d'une requete (une valeur, sans mise en forme)
query() { # $1 = role, $2 = SQL
    psql -X -q -t -A -v ON_ERROR_STOP=1 -U "$1" -d "$DB" -c "$2"
}

pass() { echo "  ok    $1"; }
fail() { echo "  ECHEC $1"; failures=$((failures + 1)); }

# La requete doit reussir et renvoyer la valeur attendue
expect_value() { # $1 = description, $2 = role, $3 = SQL, $4 = valeur attendue
    if actual=$(query "$2" "$3" 2>&1) && [ "$actual" = "$4" ]; then
        pass "$1"
    else
        fail "$1 (attendu : $4, obtenu : $actual)"
    fi
}

# La requete doit etre refusee, avec un message contenant $4
expect_refused() { # $1 = description, $2 = role, $3 = SQL, $4 = extrait du message d'erreur
    if output=$(query "$2" "$3" 2>&1); then
        fail "$1 (accepte alors qu'il devait etre refuse)"
    elif printf '%s' "$output" | grep -q "$4"; then
        pass "$1"
    else
        fail "$1 (refuse, mais pas pour la bonne raison : $output)"
    fi
}

insert_as() { # $1 = role, $2 = action
    query "$1" "INSERT INTO audit.audit_logs (actor_type, actor_id, action) VALUES ('SYSTEM', 'test', '$2')"
}

echo "Journal d'audit : tests sur PostgreSQL ($DB)"

echo "1. Ajout et chainage"
insert_as backend TEST_ONE
insert_as backend TEST_TWO
insert_as backend TEST_THREE
expect_value "le backend peut ajouter des lignes" backend \
    "SELECT count(*) FROM audit.audit_logs" 3
expect_value "la 1re ligne n'a pas de precedente" backend \
    "SELECT prev_hash IS NULL FROM audit.audit_logs ORDER BY id LIMIT 1" t
expect_value "chaque ligne contient l'empreinte de la precedente" backend \
    "SELECT count(*) FROM (SELECT prev_hash, lag(hash) OVER (ORDER BY id) AS previous FROM audit.audit_logs) c WHERE prev_hash IS NOT DISTINCT FROM previous" 3
expect_value "la chaine est intacte" backend \
    "SELECT count(*) FROM audit.verify_chain()" 0
expect_value "numeros consecutifs, sans trou (un trou ressemblerait a une suppression)" backend \
    "SELECT string_agg(id::text, ',' ORDER BY id) FROM audit.audit_logs" "1,2,3"

echo "2. Le numero et la date sont fixes par PostgreSQL"
query backend "INSERT INTO audit.audit_logs (id, occurred_at, actor_type, action, prev_hash, hash)
    VALUES (999999, '2000-01-01T00:00:00Z', 'SYSTEM', 'TEST_BACKDATED', repeat('0', 64), repeat('0', 64))"
expect_value "un numero impose par l'application est ignore" backend \
    "SELECT count(*) FROM audit.audit_logs WHERE id = 999999" 0
expect_value "une date antidatee est remplacee par l'heure reelle" backend \
    "SELECT occurred_at > now() - interval '1 hour' FROM audit.audit_logs WHERE action = 'TEST_BACKDATED'" t
expect_value "une empreinte imposee par l'application est recalculee" backend \
    "SELECT count(*) FROM audit.verify_chain()" 0

echo "3. Le backend ne peut ni modifier ni supprimer"
expect_refused "UPDATE refuse au backend" backend \
    "UPDATE audit.audit_logs SET action = 'FALSIFIE'" "permission denied"
expect_refused "DELETE refuse au backend" backend \
    "DELETE FROM audit.audit_logs" "permission denied"
expect_refused "TRUNCATE refuse au backend" backend \
    "TRUNCATE audit.audit_logs" "permission denied"

echo "4. Meme l'administrateur ne peut ni modifier ni supprimer (trigger)"
expect_refused "UPDATE refuse a l'administrateur" "$ADMIN" \
    "UPDATE audit.audit_logs SET action = 'FALSIFIE'" "ajout seul"
expect_refused "DELETE refuse a l'administrateur" "$ADMIN" \
    "DELETE FROM audit.audit_logs" "ajout seul"
expect_refused "TRUNCATE refuse a l'administrateur" "$ADMIN" \
    "TRUNCATE audit.audit_logs" "ajout seul"

echo "5. Les agents n'ont aucun acces (le backend audite pour eux)"
expect_refused "INSERT refuse aux agents" agents \
    "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('USER', 'FAUSSE_APPROBATION')" "permission denied"
expect_refused "SELECT refuse aux agents" agents \
    "SELECT count(*) FROM audit.audit_logs" "permission denied"
expect_refused "verify_chain refuse aux agents" agents \
    "SELECT count(*) FROM audit.verify_chain()" "permission denied"

echo "6. Valeurs controlees"
expect_refused "type d'acteur inconnu refuse" backend \
    "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('hacker', 'TEST')" "check constraint"
expect_refused "type d'acteur en minuscules refuse (regle des MAJUSCULES)" backend \
    "INSERT INTO audit.audit_logs (actor_type, action) VALUES ('user', 'TEST')" "check constraint"
expect_refused "action obligatoire" backend \
    "INSERT INTO audit.audit_logs (actor_type) VALUES ('SYSTEM')" "not-null"

echo "7. Deux ecritures en meme temps ne cassent pas la chaine"
# A ajoute une ligne, attend, en ajoute une 2e, puis valide. B ecrit pendant l'attente de A :
# il attend le verrou. Avant la correction, B avait deja tire son numero (plus petit que
# celui de la 2e ligne de A) : les maillons se croisaient et verify_chain signalait une fraude.
psql -X -q -v ON_ERROR_STOP=1 -U backend -d "$DB" -c "BEGIN;
    INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_CONCURRENT_A1');
    SELECT pg_sleep(2);
    INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_CONCURRENT_A2');
    COMMIT;" >/dev/null &
a_pid=$!
sleep 1
insert_as backend TEST_CONCURRENT_B
wait "$a_pid"
expect_value "ordre des numeros = ordre de la chaine (A1, A2, puis B)" backend \
    "SELECT string_agg(action, ',' ORDER BY id) FROM audit.audit_logs WHERE action LIKE 'TEST_CONCURRENT_%'" \
    "TEST_CONCURRENT_A1,TEST_CONCURRENT_A2,TEST_CONCURRENT_B"
expect_value "la chaine est intacte apres des ecritures simultanees" backend \
    "SELECT count(*) FROM audit.verify_chain()" 0

echo "8. Une transaction annulee ne laisse pas de trou dans la chaine"
psql -X -q -v ON_ERROR_STOP=1 -U backend -d "$DB" -c "BEGIN;
    INSERT INTO audit.audit_logs (actor_type, action) VALUES ('SYSTEM', 'TEST_ROLLED_BACK');
    ROLLBACK;" >/dev/null
insert_as backend TEST_AFTER_ROLLBACK
expect_value "la chaine est intacte apres une annulation" backend \
    "SELECT count(*) FROM audit.verify_chain()" 0

echo "9. Une fraude est detectee"
# Simulation : un administrateur malveillant desactive la protection, modifie une ligne
# et en supprime une autre. Tout est annule a la fin (ROLLBACK).
# (Script lu sur l'entree standard : psql affiche le resultat du SELECT avant le ROLLBACK)
fraud=$(psql -X -q -t -A -v ON_ERROR_STOP=1 -U "$ADMIN" -d "$DB" <<'SQL'
BEGIN;
ALTER TABLE audit.audit_logs DISABLE TRIGGER audit_logs_no_change;
UPDATE audit.audit_logs SET details = '{"falsifie": true}' WHERE action = 'TEST_TWO';
DELETE FROM audit.audit_logs WHERE action = 'TEST_CONCURRENT_A1';
SELECT string_agg(l.action || '=' || v.problem, ',' ORDER BY v.id)
  FROM audit.verify_chain() v JOIN audit.audit_logs l ON l.id = v.id;
ROLLBACK;
SQL
)
expected="TEST_TWO=contenu modifie,TEST_CONCURRENT_A2=chainage rompu"
if [ "$fraud" = "$expected" ]; then
    pass "ligne modifiee et ligne supprimee signalees"
else
    fail "fraude mal detectee (attendu : $expected, obtenu : $fraud)"
fi
expect_value "apres annulation de la fraude, la chaine est intacte" backend \
    "SELECT count(*) FROM audit.verify_chain()" 0

echo
if [ "$failures" -ne 0 ]; then
    echo "$failures test(s) en echec"
    exit 1
fi
echo "Tous les tests du journal d'audit passent"
