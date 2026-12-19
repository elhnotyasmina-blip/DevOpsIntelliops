# Sauvegardes de PostgreSQL

La base PostgreSQL de la production contient tout ce qui ne se recrée pas : utilisateurs,
sources, incidents, approbations et **journal d'audit**. Elle est sauvegardée en continu, hors
des VM, chiffrée, et chaque semaine une restauration réelle prouve que les sauvegardes servent.

## Ce qui est sauvegardé

| Données | Sauvegardées | Pourquoi |
|---|---|---|
| Base de l'application (`postgres`, vm-data) | **Oui, en continu** | Perte définitive sinon |
| Base de Keycloak (`keycloak-db`) | Non | Recréée au démarrage : le realm et les clients viennent de `infra/keycloak/`, les secrets du coffre |
| Mémoire des agents (Qdrant) | Non, sous condition | Prévue pour être recalculée à partir des documents de connaissance (`agents/knowledge/`). À confirmer par l'équipe IA quand le RAG sera écrit : si les agents y gardent des données qui n'existent nulle part ailleurs, il faudra la sauvegarder aussi |
| Mesures du monitoring (Prometheus, Grafana) | Non | Historique de courbes, sans valeur en cas de sinistre |
| Secrets | Déjà gardés | Coffre de l'équipe cloud |
| **Staging** | **Non, jamais** | Données fictives. Et **jamais** une sauvegarde de la production restaurée dans le staging (`docs/architecture/donnees-staging.md`) |

## Fonctionnement

```text
vm-data                                                stockage S3 externe
┌──────────────────────────────────────┐               (autre fournisseur ou compte)
│ postgres                             │  chaque WAL,
│   journaux de modifications (WAL) ───┼─ au plus tard ─►  chiffré (AES-256)
│                                      │  chaque minute    écrire : oui
│ postgres-sauvegarde                  │                   effacer : non (verrouillage)
│   01:00 UTC : différentielle         │                   versions gardées 35 jours
│   dimanche : complète ───────────────┼──────────────►
│     + test de restauration           │
│   mesures (port 9854) ──► Prometheus │
└──────────────────────────────────────┘
```

- **pgBackRest**, intégré à l'image `intelliops/postgres` (`infra/postgres/Dockerfile`).
- **En continu** : PostgreSQL envoie chaque journal de modifications (WAL) dès qu'il est plein,
  et au plus tard chaque minute (`archive_timeout=60`). **Perte maximale : environ une minute.**
- **Chaque nuit à 01:00 UTC** (avant la vérification du journal d'audit à 02:00) : sauvegarde
  différentielle ; **complète le dimanche**. Première installation : une complète tout de suite.
- **Retour possible à n'importe quelle minute des 30 derniers jours.** Au-delà, les sauvegardes
  sont expirées automatiquement (pas de données personnelles gardées indéfiniment, ADR 0005).
- **Chiffré avant de quitter le serveur** : le stockage ne voit que des données illisibles.
- **Test de restauration chaque dimanche**, après la complète : la dernière sauvegarde et tous
  les journaux envoyés depuis sont restaurés dans une base jetable (dossier, socket et port à
  part, sans réseau), puis `audit.verify_chain()` vérifie la chaîne du journal d'audit. La
  production n'est jamais touchée.
- `postgres-sauvegarde` lit les données de la base en **lecture seule**, sous l'utilisateur 70,
  sans aucune capacité. Il parle à PostgreSQL par une connexion locale (socket) partagée avec
  lui seul : aucun mot de passe sur le réseau.

Configuration : variables `PGBACKREST_*` de `docker-compose.prod.yml` (ancre `x-sauvegarde-env`).
Le staging n'envoie rien et n'a ni `postgres-sauvegarde`, ni secrets de sauvegarde
(`docker-compose.staging.yml`).

## Alertes

| Alerte | Quand | Gravité |
|---|---|---|
| `BackupTooOld` | Aucune sauvegarde réussie depuis 26 h (ou dépôt vide) | critique |
| `BackupFailed` | La dernière sauvegarde a échoué (nouvel essai chaque heure) | avertissement |
| `BackupRepositoryUnavailable` | Stockage injoignable ou illisible depuis 30 min (réseau, clé d'accès, clé de chiffrement) | critique |
| `WalArchivingFailing` | Les journaux de modifications ne partent plus depuis 10 min : la dernière minute n'est plus protégée, et ils remplissent le disque de vm-data | critique |
| `RestoreTestFailed` | Le dernier test de restauration a échoué, ou le journal d'audit restauré est altéré | critique |
| `RestoreTestTooOld` | Aucun test de restauration depuis 8 jours | avertissement |
| `BackupMetricsMissing` | Plus aucune mesure de `postgres-sauvegarde` depuis 15 min (conteneur arrêté, secret ou variable manquant) | critique |

Règles : `monitoring/prometheus/rules-prod/production.yml`, testées par
`monitoring/prometheus/tests/production.test.yml`.

## Commandes utiles

Depuis le dossier du projet de production sur vm-data (mêmes fichiers `-f` que le déploiement) :

```sh
docker compose ... exec postgres-sauvegarde pgbackrest info              # sauvegardes présentes
docker compose ... exec postgres-sauvegarde sauvegarde-service sauvegarder full
docker compose ... exec postgres-sauvegarde sauvegarde-service tester    # test de restauration
docker compose ... logs postgres-sauvegarde
```

## Restaurer la production

Les deux procédures ci-dessous sont jouées à chaque CI par `scripts/test-sauvegarde.sh`
(`make test-sauvegarde`).

### Sinistre : base perdue ou abîmée (disque, VM, corruption)

Retour au dernier état connu, à la minute près.

1. Arrêter tout ce qui écrit (vm-app) : `backend`, `backend-internal`, `backend-worker`,
   `backend-scheduler`, `agents-api`, `agents-worker`.
2. Sur vm-data : `docker compose ... stop postgres-sauvegarde postgres`.
3. Base perdue : partir d'un volume `pgdata` vide. Base abîmée : garder le volume, l'option
   `--delta` ne réécrit que les fichiers différents.

   ```sh
   docker compose ... run --rm --no-deps --user 70 postgres pgbackrest restore --delta
   ```

4. `docker compose ... up -d postgres` : PostgreSQL relit les journaux, puis se remet en service.
5. Vérifier le journal d'audit : `docker compose ... exec backend php artisan audit:verify`.
6. Redémarrer l'application, puis `postgres-sauvegarde`, et lancer tout de suite une sauvegarde
   complète (`sauvegarde-service sauvegarder full`).

### Erreur humaine : revenir juste avant l'erreur

Même procédure, avec l'heure (UTC) d'avant l'erreur à l'étape 3 :

```sh
docker compose ... run --rm --no-deps --user 70 postgres \
  pgbackrest restore --delta --type=time "--target=2026-12-18 14:29:00+00" --target-action=promote
```

Tout ce qui a été fait après cette heure est perdu. Les sauvegardes d'avant restent utilisables :
PostgreSQL repart sur une nouvelle « ligne de temps », pgBackRest garde les deux.

## Ce que l'équipe cloud doit savoir et décider

**Stockage**

- Un stockage **compatible S3, hors des VM** : autre fournisseur, ou au minimum autre compte, que
  les VM. Si les VM et leur compte disparaissent, les sauvegardes doivent survivre.
- **Versionnement et verrouillage des objets** (object lock) activés à la création du bucket,
  en mode **conformité** (personne, même un administrateur, ne peut raccourcir la durée), durée
  par défaut **35 jours** (30 jours de retour possible + marge).
- Règle de cycle de vie : supprimer les versions anciennes après 35 jours.
- Région : à choisir avec l'école (données personnelles : rester dans une région conforme).

**Accès du serveur** (une clé d'accès dédiée, jamais celle d'une personne)

| Autorisé | Interdit |
|---|---|
| écrire, lire, lister les objets du bucket ; « effacer » au sens versionné (pgBackRest expire les vieilles sauvegardes : le stockage pose un marqueur, la version reste protégée par le verrouillage) | effacer une version, contourner le verrouillage, modifier les règles du bucket (versionnement, verrouillage, cycle de vie) |

Un pirate qui prend vm-data peut donc écrire n'importe quoi, mais pas détruire les
sauvegardes des 35 derniers jours.

**Clé de chiffrement**

- Créée **une seule fois** (`openssl rand -base64 48`), rangée dans le coffre **et** hors ligne
  (par exemple sur papier dans un coffre de l'école, connue de deux personnes). Perdue ou
  changée : toutes les sauvegardes existantes deviennent illisibles.
- Fichier sur vm-data : `secrets/sauvegarde/secrets.conf` (`secrets/README.md`).

**Réseau** : sortie HTTPS (443) de vm-data vers l'adresse du stockage, rien d'autre.

**Variables du `.env` de production** : `SAUVEGARDE_S3_BUCKET`, `SAUVEGARDE_S3_ENDPOINT`,
`SAUVEGARDE_S3_REGION`, `SAUVEGARDE_S3_URI_STYLE` (`.env.example`). Le staging n'en a pas besoin.

**Disque de vm-data** : prévoir en plus la taille de la base, pour le test de restauration
du dimanche (volume `postgres_restauration`, vidé après le test), et de la marge pour les
journaux de modifications si le stockage est injoignable quelques heures.

**Archive du journal d'audit** (ADR 0005) : la durée de conservation du fichier d'archive, gardé
hors du serveur dans une sauvegarde chiffrée, reste à décider avec l'école.
