# Keycloak : authentification des agents

Les agents Python appellent les routes internes du backend avec un **jeton d'accès (JWT) délivré par Keycloak**. Décision et alternatives écartées : [ADR 0004](../adr/0004-authentification-agents-keycloak.md). Règles d'échange : [contrat d'échange, section 4](../contrat-echange.md).

## Fonctionnement

```
              réseau backend-net (interne)
 ┌──────────┐  1. client_id + client_secret   ┌──────────┐
 │  agents  │ ──────────────────────────────▶ │ keycloak │
 │ (Python) │ ◀────────── 2. JWT, 5 min ───── │          │
 └────┬─────┘                                 └────▲─────┘
      │ 3. POST /api/v1/internal/events             │ 4. clés publiques (JWKS),
      │    Authorization: Bearer <JWT>              │    mises en cache
      ▼                                             │
 ┌────────────────────┐                             │
 │  backend-internal  │ ────────────────────────────┘
 │  vérifie le JWT    │ 5. 201 / 401 / 403
 └────────────────────┘
```

- **Keycloak** fabrique les jetons. Sa configuration est écrite dans un fichier : [`infra/keycloak/realm-intelliops.json`](../../infra/keycloak/realm-intelliops.json).
- **Le backend** (`backend-internal`) vérifie chaque jeton **lui-même**, avec les clés publiques de Keycloak : il ne détient aucun secret.
- **Le frontend et Internet** ne peuvent joindre ni Keycloak ni `backend-internal` : ils ne sont pas sur le réseau `backend-net`.

### Le royaume `intelliops`

| Élément | Valeur |
|---|---|
| Destinataire des jetons (`aud`) | `intelliops-backend` |
| Durée de vie d'un jeton | 5 minutes |
| Signature | RS256 |
| Clients | Un par agent, confidentiels, seul le flux « client credentials » est autorisé (pas de connexion humaine) |

**Une identité par agent, chacune avec ses seuls droits** (détail des routes : contrat d'échange, section 4) :

| Identité (`client_id`) | Secret (variable) | Droits |
|---|---|---|
| `intelliops-agent-extraction` (agent 1) | `AGENT_EXTRACTION_SECRET` | `events:write` |
| `intelliops-agent-analysis` (agent 2) | `AGENT_ANALYSIS_SECRET` | `events:ignore`, `incidents:write`, `settings:read` |
| `intelliops-agent-notification` (agent 3) | `AGENT_NOTIFICATION_SECRET` | `recipients:read`, `notifications:write` |
| `intelliops-orchestrator` (orchestrateur) | `ORCHESTRATOR_SECRET` | `approvals:write`, `actions:report` |

Un agent qui appelle une route dont il n'a pas le droit reçoit `403`, même avec un jeton valide.

### Dans le backend

| Fichier | Rôle |
|---|---|
| `app/Shared/Http/Middleware/VerifyAgentJwt.php` | Middleware `agent.jwt` : `401` si l'agent n'est pas reconnu, `403` s'il n'a pas le droit de la route |
| `app/Shared/Security/KeycloakAgentAuthenticator.php` | Vérifie le JWT : algorithme, signature, expiration, émetteur, destinataire, client, type |
| `app/Shared/Security/KeycloakJwks.php` | Clés publiques de Keycloak : cache, rechargement limité, clé de signature seulement |
| `app/Shared/Security/DenyAllAgentAuthenticator.php` | Utilisé si l'émetteur Keycloak n'est pas configuré : refuse tout (fermé par défaut) |
| `config/services.php` (`keycloak`) | Émetteur (`KEYCLOAK_ISSUER`), destinataire, **liste des clients autorisés**, tolérance d'horloge |

## En développement

Rien à configurer : `docker compose up -d` démarre Keycloak avec des valeurs de développement (base intégrée, secrets `dev-only-extraction-secret`, `dev-only-analysis-secret`, `dev-only-notification-secret`, `dev-only-orchestrator-secret`).

| Besoin | Comment |
|---|---|
| Console d'administration | http://localhost:8180, identifiant `admin`, mot de passe `admin` |
| Appliquer une modification de `realm-intelliops.json` | `docker compose up -d --force-recreate keycloak` (le royaume n'est importé qu'à la **création** du conteneur) |
| Obtenir un jeton à la main, comme un agent | Depuis un conteneur de `backend-net` (voir plus bas). Un jeton demandé depuis ta machine (`localhost:8180`) a un autre émetteur : le backend le refuse, c'est voulu |
| Tester une route interne | Dans les tests PHP : étendre `Tests\InternalApiTestCase` et utiliser `actingAsAgent(['events:write'])` (par défaut, l'agent 1) |

Exemple pour l'agent 1 (remplacer l'identifiant et le secret pour un autre agent) :

```powershell
docker run --rm --network intelliops_backend-net alpine:3.22 wget -qO- `
  --post-data "grant_type=client_credentials&client_id=intelliops-agent-extraction&client_secret=dev-only-extraction-secret" `
  http://keycloak:8080/realms/intelliops/protocol/openid-connect/token
```

### Après la fusion de Keycloak (une seule fois)

Le backend utilise une nouvelle bibliothèque (`firebase/php-jwt`). Le volume Docker `vendor` ne se met pas à jour tout seul :

```powershell
docker compose exec backend composer install
```

Sans cette commande, `backend-internal` échoue au premier appel d'un agent (classe introuvable).

### Erreur de certificat avec Composer (Avast et autres antivirus)

Symptôme : `curl error 60 ... unable to get local issuer certificate`. L'antivirus inspecte les connexions HTTPS et les signe avec son propre certificat. **Ne pas désactiver la vérification** : ajouter ce certificat aux autorités de confiance.

1. Exporter le certificat racine de l'antivirus (exemple pour Avast, PowerShell) :
   ```powershell
   $c = Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -match 'Avast Web/Mail Shield Root' } | Select-Object -First 1
   "-----BEGIN CERTIFICATE-----`n" + [Convert]::ToBase64String($c.RawData, 'InsertLineBreaks') + "`n-----END CERTIFICATE-----" | Out-File -Encoding ascii avast-root.pem
   ```
2. L'ajouter pour la commande Composer, dans le conteneur :
   ```powershell
   docker compose cp avast-root.pem backend:/tmp/avast-root.pem
   docker compose exec backend sh -c "cat /etc/ssl/certs/ca-certificates.crt /tmp/avast-root.pem > /tmp/ca-bundle.pem && SSL_CERT_FILE=/tmp/ca-bundle.pem composer install"
   ```

## Ajouter une route interne (et son droit)

1. La route va dans `app/Modules/<Module>/Routes/internal.php`, avec son droit : `->middleware('agent.jwt:incidents:write')`. Le middleware `agent.jwt` sans droit et la limite de débit sont déjà posés automatiquement sur toutes les routes internes.
2. Le droit existe déjà dans le fichier du royaume s'il fait partie de la liste décidée (contrat, section 4). Sinon : un `clientScope` de plus, et son nom dans `defaultClientScopes` de **la seule identité** qui en a besoin.
3. Il est déclaré dans `docs/openapi.yaml` (`components.securitySchemes.agentToken`) et dans la section 4 du contrat.

## En production

### Secrets (obligatoires)

Docker Compose refuse de démarrer sans eux (`docker-compose.prod.yml`).

| Variable | Rôle | Générer avec |
|---|---|---|
| `AGENT_EXTRACTION_SECRET`, `AGENT_ANALYSIS_SECRET`, `AGENT_NOTIFICATION_SECRET`, `ORCHESTRATOR_SECRET` | Secret de chaque identité, connu de Keycloak et des agents. **Un secret différent par identité** | `make agent-secret`, une fois par variable |
| `KEYCLOAK_ADMIN_PASSWORD` | Mot de passe de l'administrateur Keycloak | `make agent-secret` |
| `KEYCLOAK_DB_PASSWORD` | Mot de passe de la base dédiée à Keycloak (`keycloak-db`) | `make agent-secret` |

- Uniquement dans le `.env` du serveur (`chmod 600`), jamais dans Git, jamais par messagerie.
- Plus tard : coffre Ansible, puis Secrets Kubernetes (dossier d'architecture, section 10.1).

### Premier démarrage

- Keycloak a **sa propre base PostgreSQL** (`keycloak-db`), séparée de celle de l'application. Elle n'existe qu'en production, sur le réseau `keycloak-db-net` que seul Keycloak rejoint : ni le backend ni les agents ne peuvent l'atteindre. Ses données sont dans le volume `keycloak_pgdata`, **à sauvegarder** comme la base de l'application.
- Keycloak importe le royaume au premier démarrage, puis le garde dans sa base. Ce premier démarrage prend **environ 3 minutes** (création des tables) : le conteneur reste « starting » pendant ce temps, c'est normal.
- ⚠️ **Les modifications ultérieures de `realm-intelliops.json` ne sont pas réappliquées** en production (l'import ignore un royaume qui existe déjà). Elles se font par la console d'administration ou l'outil `kcadm.sh`, et le fichier est mis à jour en même temps pour rester la référence.

### Console d'administration

Jamais publiée en production (aucun port). Pour un accès ponctuel, passer par un tunnel SSH vers le serveur, jamais par un port ouvert.

### Changer le secret d'une identité (fuite, départ d'un membre)

Chaque identité a son propre secret : on ne change que celui qui est concerné. À tester sur l'environnement de test avant la première utilisation en production. Exemple pour l'agent 1 :

```sh
# 1. Nouveau secret
make agent-secret
# 2. Le remplacer dans Keycloak (le royaume existe déjà : le .env seul ne suffit pas)
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh config credentials \
  --server http://localhost:8080 --realm master --user admin --password "$KEYCLOAK_ADMIN_PASSWORD"
ID=$(docker compose exec keycloak /opt/keycloak/bin/kcadm.sh get clients -r intelliops \
  -q clientId=intelliops-agent-extraction --fields id --format csv --noquotes)
docker compose exec keycloak /opt/keycloak/bin/kcadm.sh update clients/$ID -r intelliops -s "secret=<nouveau secret>"
# 3. Mettre le même secret dans AGENT_EXTRACTION_SECRET du .env, puis redémarrer les agents
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d agents-api agents-worker
```

Les jetons déjà délivrés restent valables au plus 5 minutes : pas d'action supplémentaire.

### En cas de fuite du secret

1. Changer le secret immédiatement (procédure ci-dessus).
2. Consulter le journal d'audit : messages reçus avec l'acteur `agent` pendant la période concernée.
3. Supprimer les données créées frauduleusement, en le notant dans l'audit.
4. Identifier l'origine de la fuite.

## Diagnostic

| Symptôme | Cause probable |
|---|---|
| `401` alors que l'agent envoie un jeton | Émetteur différent (jeton demandé via `localhost:8180` au lieu de `keycloak:8080`), jeton expiré, horloges décalées de plus de 30 s, Keycloak injoignable au premier appel. Les logs du backend donnent la raison (`Jeton agent refuse`, sans le jeton) |
| `403` | Le jeton n'a pas le droit exigé par la route : vérifier le claim `scope` et le fichier du royaume |
| `404` sur `/api/v1/internal/...` | Appel envoyé au backend **public** au lieu de `backend-internal` |
| Keycloak `starting` longtemps | Premier démarrage : environ 3 minutes en production. Au-delà de 5 minutes il passe `unhealthy` : `docker compose logs keycloak` |
| `503` en demandant un jeton | Keycloak n'a pas fini de démarrer (« Request received during bootstrapping ») : attendre qu'il soit `healthy` |
| Keycloak ne démarre pas en production | `keycloak-db` pas `healthy`, ou `KEYCLOAK_DB_PASSWORD` changé après la création du volume (le mot de passe est fixé à la première initialisation) |
| `Class "Firebase\JWT\JWT" not found` | `composer install` pas fait dans le volume Docker (voir plus haut) |
