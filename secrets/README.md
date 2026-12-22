# Secrets de production (monitoring, webhooks, HTTPS, sauvegardes)

Ce dossier contient les secrets lus par le monitoring, par l'agent 1 (webhooks des sources) et
par le portier HTTPS et les sauvegardes de PostgreSQL **en production**. Seul ce fichier est
dans Git : tout le reste est ignoré (`.gitignore`). Ne jamais copier un secret dans un ticket,
un message ou un email.

| Fichier | Obligatoire | Contenu | Propriétaire et droits |
|---|---|---|---|
| `grafana_admin_password` | **Oui** | Mot de passe du compte administrateur de Grafana (12 caractères minimum, majuscule, minuscule, chiffre, symbole) | `chown 472:0` puis `chmod 400` (Grafana tourne sous l'utilisateur 472) |
| `grafana/comptes/<nom>` | Créé par `scripts/grafana-comptes.sh` | Mot de passe initial d'un compte Grafana nominatif (`monitoring/grafana/comptes.txt`). À remettre en main propre, **effacé** une fois changé par la personne | Créé en `600`, au nom de celui qui lance le script (lu par lui seul) |
| `prometheus_client_secret` | **Oui** | Secret du client Keycloak `intelliops-prometheus` : **la même valeur** que `PROMETHEUS_CLIENT_SECRET` du `.env` (lue par Keycloak) | `chown 65534` puis `chmod 400` (Prometheus tourne sous `nobody`) |
| `collecteur/password-prod` | Plusieurs VM | Mot de passe d'envoi des mesures de **production** (vm-app, vm-data, vm-llm). Créé par `scripts/monitoring-secrets.sh` | `chown 65534` puis `chmod 400` (le collecteur tourne sous `nobody`) |
| `collecteur/password-staging` | Plusieurs VM, avec staging | Mot de passe d'envoi des mesures de **staging**, dans le projet de staging seulement (vm-app, vm-data) | idem |
| `reception/reception.crt` | Plusieurs VM | Certificat HTTPS de la réception, **pas secret** (sur les 4 VM) | `chmod 444` (lu par la réception et les collecteurs) |
| `reception/reception.key` | Plusieurs VM | Clé privée du certificat, **sur vm-monitoring seulement** | `chown 101` puis `chmod 400` (nginx tourne sous l'utilisateur 101) |
| `reception/htpasswd` | Plusieurs VM | Empreintes des deux mots de passe des collecteurs (prod et staging), **sur vm-monitoring seulement** | idem |
| `alertmanager/smtp_password` | Si `ALERT_SMTP_USERNAME` est renseigné | Mot de passe du compte email qui envoie les alertes | `chown 65534 ...` puis `chmod 400` (Alertmanager tourne sous `nobody`) |
| `alertmanager/teams_webhook_url` | Non | Adresse du webhook Teams. Présent = les alertes partent aussi sur Teams | idem |
| `alertmanager/watchdog_url` | Non | Adresse d'un service de surveillance externe qui doit recevoir la sentinelle | idem |
| `edge/dns_token` | Mode `acme` (défaut) | Jeton du fournisseur DNS, limité à la zone des noms d'IntelliOps (droit « modifier les enregistrements DNS » seulement). `docs/architecture/https.md` | `chown root` puis `chmod 400` (le portier tourne sous root, sans aucune capacité) |
| `edge/prod.crt`, `edge/prod.key` | Mode `fichiers` | Certificat (chaîne complète) et clé du nom de l'application | `.crt` en `444`, `.key` : `chown root`, `chmod 400` |
| `edge/staging.crt`, `edge/staging.key` | Mode `fichiers`, si le staging ou ses webhooks ont un nom | idem pour le staging (les deux noms dans le même certificat). La clé d'une autorité de test (`scripts/edge-certificat.sh`) ne va **jamais** sur un serveur | idem |
| `mailpit/htpasswd` | Staging (vm-app) | Mot de passe de l'équipe pour lire la boîte de test du staging (`docs/architecture/emails.md`) | `chown 65534` puis `chmod 400` (Mailpit tourne sous `nobody`) |
| `sauvegarde/secrets.conf` | **Oui** (vm-data, production) | Clé de chiffrement des sauvegardes et clé d'accès au stockage S3 (`docs/architecture/sauvegardes.md`). Format ci-dessous. La clé de chiffrement est créée **une seule fois**, rangée dans le coffre **et** hors ligne : perdue ou changée, les sauvegardes existantes deviennent illisibles | `chown 70` puis `chmod 400` (PostgreSQL et postgres-sauvegarde tournent sous l'utilisateur 70) |
| `webhooks/<source>` (`gitlab`, `trivy`…, en minuscules) | Pour chaque source branchée | Secret de la source : donné par GitLab (signing token), ou `make webhook-secret` pour les autres. Absent = source refusée. Staging : un secret à part, jamais celui de la production | `chown 10001` puis `chmod 400` (les agents tournent sous l'utilisateur 10001) |

Créer un fichier sans laisser le secret dans l'historique du terminal :

```sh
# Grafana
read -rs MDP && printf '%s' "$MDP" > secrets/grafana_admin_password && unset MDP
sudo chown 472:0 secrets/grafana_admin_password && sudo chmod 400 secrets/grafana_admin_password

# Prometheus : copie de PROMETHEUS_CLIENT_SECRET du .env (a refaire si on change ce secret)
sed -n 's/^PROMETHEUS_CLIENT_SECRET=//p' .env | tr -d '\r\n' > secrets/prometheus_client_secret
sudo chown 65534 secrets/prometheus_client_secret && sudo chmod 400 secrets/prometheus_client_secret

# Alertmanager : le dossier aussi doit appartenir a "nobody" (65534), sinon il ne peut pas l'ouvrir
sudo install -d -m 700 -o 65534 secrets/alertmanager
read -rs MDP && printf '%s' "$MDP" | sudo tee secrets/alertmanager/smtp_password >/dev/null && unset MDP
sudo chown 65534 secrets/alertmanager/smtp_password && sudo chmod 400 secrets/alertmanager/smtp_password
```

```sh
# Boite de test du staging : empreinte du mot de passe, jamais le mot de passe lui-meme
sudo install -d -m 700 -o 65534 secrets/mailpit
read -rs MDP && printf 'equipe:%s\n' "$(printf '%s' "$MDP" | openssl passwd -6 -stdin)" \
  | sudo tee secrets/mailpit/htpasswd >/dev/null && unset MDP
sudo chown 65534 secrets/mailpit/htpasswd && sudo chmod 400 secrets/mailpit/htpasswd
```

```sh
# Sauvegardes de PostgreSQL (vm-data, production). Cle de chiffrement : creee UNE fois
# (openssl rand -base64 48), gardee dans le coffre et hors ligne, jamais regeneree.
# Cles d'acces au stockage : donnees par l'equipe cloud (ecrire et lire, jamais effacer).
sudo install -d -m 700 -o 70 secrets/sauvegarde
read -rs CHIFFREMENT && read -rs S3_CLE && read -rs S3_SECRETE \
  && printf '[global]\nrepo1-cipher-pass=%s\nrepo1-s3-key=%s\nrepo1-s3-key-secret=%s\n' \
     "$CHIFFREMENT" "$S3_CLE" "$S3_SECRETE" | sudo tee secrets/sauvegarde/secrets.conf >/dev/null \
  && unset CHIFFREMENT S3_CLE S3_SECRETE
sudo chown 70 secrets/sauvegarde/secrets.conf && sudo chmod 400 secrets/sauvegarde/secrets.conf
```

```sh
# Webhook d'une source (ici GitLab) : le dossier aussi doit appartenir aux agents (10001)
sudo install -d -m 700 -o 10001 secrets/webhooks
read -rs SECRET && printf '%s\n' "$SECRET" | sudo tee secrets/webhooks/gitlab >/dev/null && unset SECRET
sudo chown 10001 secrets/webhooks/gitlab && sudo chmod 400 secrets/webhooks/gitlab
```

Lu à chaque message, sans redémarrage. Remplacement : `docs/architecture/sources.md`.

Le mot de passe de Grafana n'est lu qu'au **premier** démarrage. Pour le changer ensuite :

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec grafana \
  grafana cli admin reset-admin-password '<nouveau mot de passe>'
```

Guide complet : `docs/architecture/monitoring.md`, section « Guide des responsables de production ».
