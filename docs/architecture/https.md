# HTTPS : le portier (Traefik)

En production, une seule porte est ouverte sur Internet : **le portier**, un Traefik
(`traefik`, profil `edge`). Il chiffre (HTTPS), vérifie le nom demandé, puis passe la requête
au bon service. Rien d'autre n'est publié : ni le frontend, ni l'entrée des webhooks, ni les
bases. Grafana reste sur `127.0.0.1` (tunnel SSH ou VPN, `monitoring.md`).

```
                       ┌──────────── portier (Traefik, 80 et 443) ─────────────┐
Internet ──HTTPS──►    │ app.<domaine>         → frontend-prod     (tous)      │
                       │ staging.<domaine>     → frontend-staging  (adresses   │
                       │                                            autorisées)│
                       │ hooks.<domaine>/ingest/ → webhooks-prod   (sources)   │
                       │ hooks-staging.<domaine>/ingest/ → webhooks-staging    │
                       │                         (fermé par défaut)            │
                       └───────────────────────────────────────────────────────┘
   http://… ──► redirigé vers https://…        tout autre nom ──► refusé
```

## Règles appliquées

| Règle | Effet |
|---|---|
| HTTP redirigé vers HTTPS | Aucune page servie en clair |
| HSTS (1 an) | Le navigateur refuse ensuite le HTTP pour ce nom |
| TLS 1.2 minimum, suites ECDHE (AES-GCM, ChaCha20) | Pas de protocole ni de chiffrement dépassé |
| `sniStrict` | Un nom inconnu (ou une connexion par adresse IP) est refusé |
| Staging réservé (`EDGE_STAGING_IP_AUTORISEES`) | Liste vide = personne. Le staging n'est jamais ouvert à tout Internet |
| Webhooks : seulement `/ingest/` sur leur nom | Le reste de ce nom répond `404` |
| Limite de débit (100 requêtes/s en moyenne, pointes de 200) | Freine les rafales |
| En-têtes `Server` et `X-Powered-By` retirés | Ne dit pas quel logiciel répond |
| Vraie adresse du client | Le portier l'ajoute à `X-Forwarded-For` ; le frontend et l'entrée des webhooks ne la lisent que si la connexion vient d'un réseau privé : un en-tête inventé par le client est ignoré |
| **Sans le socket Docker** | Les routes sont écrites dans un fichier (`infra/edge/routes.yml`). Un portier compromis ne peut pas piloter Docker |
| Durcissement | Système de fichiers en lecture seule, aucune capacité Linux, pas d'élévation de privilèges, 0,5 CPU et 128 Mo |

Côté backend, rien à coder : il fait déjà confiance aux relais des réseaux privés
(`config/app.php`, `trusted_proxies`). La production force `SESSION_SECURE_COOKIE=true` : le
cookie de session ne part jamais en HTTP.

## Certificats : deux modes (`EDGE_CERTIFICATS`)

| Mode | Quand | Ce qu'il faut |
|---|---|---|
| `acme` (défaut) | Noms publics gérés chez un fournisseur DNS | Let's Encrypt par le **DNS** (DNS-01) : certificats créés et renouvelés seuls. `EDGE_ACME_EMAIL`, `EDGE_DNS_FOURNISSEUR` (nom pour Traefik : `cloudflare`, `ovh`, `route53`…), `EDGE_DNS_VARIABLE` (nom de la variable du jeton, par exemple `CF_DNS_API_TOKEN`), jeton dans `secrets/edge/dns_token` |
| `fichiers` | Certificat fourni par l'entreprise, ou essais | `secrets/edge/prod.crt` et `prod.key` (et `staging.crt`, `staging.key` si le staging ou ses webhooks ont un nom : les deux noms dans le certificat). À renouveler à la main avant expiration |

Le mode DNS fonctionne même si le serveur n'est pas joignable depuis Internet, et ne demande
aucun port en plus. Le jeton DNS ne doit pouvoir modifier **que** la zone concernée (droit
« modifier les enregistrements DNS », rien d'autre). Pour un essai sans toucher aux limites de
Let's Encrypt : `EDGE_ACME_SERVEUR=https://acme-staging-v02.api.letsencrypt.org/directory`.

Certificats de test (mode `fichiers`) : `sh scripts/edge-certificat.sh <dossier> prod <nom>…`.
Le script crée une autorité de test dans `<dossier>/autorite/` (à installer sur les postes
qui testent) puis le certificat du site. La clé de l'autorité ne va **jamais** sur un serveur.

Au démarrage, `infra/edge/demarrer.sh` vérifie la configuration (noms, adresses, fichiers
présents) : une erreur arrête le portier avec un message `portier HTTPS : …`, au lieu de
servir un site mal protégé.

## Variables (`.env`)

| Variable | Rôle |
|---|---|
| `EDGE_APP_DOMAINE` | Nom de l'application (obligatoire) |
| `EDGE_STAGING_DOMAINE` | Nom du staging. Vide = pas de route |
| `EDGE_STAGING_IP_AUTORISEES` | Adresses ou plages autorisées sur le staging, séparées par des virgules (VPN de l'équipe…). Vide = personne |
| `EDGE_HOOKS_DOMAINE` | Nom de l'entrée des webhooks. Vide = pas de route |
| `EDGE_HOOKS_STAGING_DOMAINE` | Nom de l'entrée des webhooks du staging, différent de tous les autres (sinon le portier refuse de démarrer). Vide (défaut) = pas de route |
| `EDGE_CERTIFICATS` | `acme` ou `fichiers` |
| `EDGE_ACME_EMAIL`, `EDGE_DNS_FOURNISSEUR`, `EDGE_DNS_VARIABLE`, `EDGE_ACME_SERVEUR` | Mode `acme` |
| `EDGE_BIND`, `EDGE_HTTP_PORT`, `EDGE_HTTPS_PORT` | Adresse et ports d'écoute (défaut : toutes les adresses, 80 et 443) |

## Fichiers

| Fichier | Rôle |
|---|---|
| `infra/edge/demarrer.sh` | Vérifie la configuration, puis lance Traefik (réglages fixes) |
| `infra/edge/routes.yml` | Routes, règles de sécurité, TLS ; rempli avec les variables `EDGE_*` |
| `infra/edge/compose/partage.yml` | Plusieurs VM : projet partagé de vm-app, qui ne fait tourner **que** le portier |
| `infra/edge/compose/vm-app.yml` | Plusieurs VM : projets prod et staging de vm-app (réseau `edge` créé par le projet partagé) |
| `scripts/edge-certificat.sh` | Certificats de test |
| `scripts/test-edge.sh` | Test automatique (`make test-edge`, job CI `test-edge`) |

## Un seul serveur

`make prod` démarre le portier avec le reste. Le frontend est relié au portier par le réseau
`intelliops-edge-prod`.

## Plusieurs VM (prod et staging)

Un **seul** portier sur vm-app, pour les deux environnements, dans le projet partagé
(`INTELLIOPS_ENV=prod`) :

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.vm-app.yml \
  -f infra/edge/compose/partage.yml up -d
```

Il crée deux réseaux, `intelliops-edge-prod` et `intelliops-edge-staging` : chaque frontend
n'est que sur celui de son environnement (noms `frontend-prod`, `frontend-staging`). Le
staging ne voit donc rien de la production.

Les projets prod et staging de vm-app ajoutent `infra/edge/compose/vm-app.yml` après
`monitoring/compose/vm-app.yml` (et avant `docker-compose.staging.yml`). Ordre :

1. projet partagé (portier et réseaux) **avant** les projets d'environnement ;
2. pour l'arrêter (`down`), arrêter d'abord les projets d'environnement : Docker refuse de
   supprimer un réseau encore utilisé.

## Ce que l'équipe cloud doit faire et décider

- **Noms DNS** : choisir les noms (application, staging, webhooks, webhooks du staging) et les faire pointer vers
  l'adresse publique de vm-app (ou du serveur).
- **Fournisseur DNS** et **jeton** limité à la zone, rangé dans le coffre de secrets puis
  dans `secrets/edge/dns_token` (`chmod 400`). Ou bien, si l'entreprise impose ses
  certificats : mode `fichiers`.
- **Pare-feu** : ouvrir **443** et **80** (redirection) sur vm-app ; fermer les anciens ports
  du frontend et des webhooks (8080, 8090), qui ne sont plus publiés.
- **Adresses autorisées sur le staging** (`EDGE_STAGING_IP_AUTORISEES`) : celles du VPN ou
  des postes de l'équipe.
- Déployer le projet partagé de vm-app avant les projets prod et staging.

## Limites connues

- Le refus de TLS 1.0 et 1.1 est garanti par la configuration (`minVersion`) ; le client du
  test ne sait plus parler ces versions, il ne peut donc pas le vérifier lui-même.
- Le chiffrement s'arrête au portier : entre le portier et les frontends (même machine,
  réseau Docker privé), le trafic est en HTTP. Le chiffrement entre VM est un chantier à part.
- `EDGE_STAGING_IP_AUTORISEES` ne s'applique pas aux webhooks du staging : GitLab.com doit pouvoir
  les joindre. Leur entrée filtre elle-même les adresses (`WEBHOOK_SOURCES`) et les agents vérifient
  la signature (`sources.md`).
