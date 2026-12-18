# Sources : configuration et sécurité

Comment brancher un outil surveillé sur IntelliOps. Décisions : [ADR 0006](../adr/0006-securite-webhooks-sources.md).

```
GitLab.com ──HTTPS──► proxy de l'entreprise ──► webhook-gateway ──► agents-api
            signé          (certificat)         (adresse, IP,       (signature)
                                                 taille, débit)
```

## État

| Source | Preuve de l'expéditeur | Configurable et testable | Messages lus par l'agent 1 |
|---|---|---|---|
| GitLab | Signature | Oui | Oui (pipelines et jobs en échec) |
| Jenkins, Trivy, ZAP | Signature (`scripts/send_webhook.py`) | Oui | Pas encore |
| SonarQube | Signature | Oui | Pas encore |
| Prometheus, Docker, Kubernetes | Jeton (Alertmanager) | Oui | Pas encore |
| Logs Linux | Jeton (Fluent Bit) | Oui | Pas encore |

« Pas encore » : l'expéditeur est vérifié, la réponse est `202` avec `"processed": false`, et le
message **n'est pas conservé**. Pour GitLab, l'événement est lu mais pas encore enregistré : il manque
la route `POST /api/v1/internal/events` du backend et l'envoi par l'agent 1.

## En développement

```sh
make up               # la plateforme
make webhooks         # cree les secrets de dev manquants, ouvre les 9 sources sur 127.0.0.1:8090
make webhooks-check   # envoie un message d'exemple a chaque source et verifie la reponse
make test-webhooks    # tout tester, sur des conteneurs jetables
```

Messages d'exemple : `scripts/samples/webhooks/`. Écrits à la main (sauf GitLab) : ils montrent la
forme des messages, pas tous les cas réels. Les secrets de dev ne servent **jamais** en production.

## Choisir les sources ouvertes en production

Seules les sources de `WEBHOOK_SOURCES` (`.env`) ont une adresse publique. Les autres répondent `404` :

```sh
WEBHOOK_SOURCES="gitlab trivy=any prometheus=203.0.113.7"
```

| Écriture | Qui peut appeler |
|---|---|
| `gitlab` | Les adresses de GitLab.com |
| `trivy=any` | Toutes les adresses : les runners de GitLab.com n'ont pas d'adresse fixe. La signature protège. **Refusé** pour les sources à jeton |
| `prometheus=IP,IP/24` | Ces adresses seulement |

**Ajouter une source plus tard**, sans modifier le code :

1. Installer son secret : `secrets/webhooks/<source>` ([`secrets/README.md`](../../secrets/README.md)).
2. L'ajouter à `WEBHOOK_SOURCES`, puis `make prod-webhooks`.
3. Configurer l'outil (sections ci-dessous) et vérifier qu'il reçoit `200` ou `202`.
4. La créer et l'activer dans Paramètres > Sources.

**Retirer une source** : supprimer son secret (effet immédiat), puis la retirer de `WEBHOOK_SOURCES`.

## Brancher GitLab.com en production

À faire dans cet ordre : l'entrée n'est ouverte qu'à la fin.

1. **HTTPS** : sur le proxy de l'entreprise, relayer `https://<domaine>/ingest/gitlab` vers
   `127.0.0.1:8090`. Le proxy doit **ajouter** l'adresse du client à `X-Forwarded-For`
   (nginx : `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`), sinon tout est
   refusé en `403`. Il ne doit pas modifier le corps : la signature serait fausse.
2. **IntelliOps**, Paramètres > Sources : créer la source `GITLAB`, la laisser inactive.
3. **GitLab**, projet surveillé > Settings > Webhooks > Add new webhook :
   - URL : `https://<domaine>/ingest/gitlab` ;
   - **Generate signing token** : copier le jeton `whsec_…`, affiché **une seule fois** ;
   - laisser « Secret token » vide ;
   - cocher seulement **Pipeline events** et **Job events** (les autres sont refusés en `422`) ;
   - garder la vérification SSL activée.
4. **Serveur** : enregistrer le jeton dans `secrets/webhooks/gitlab` (commandes :
   [`secrets/README.md`](../../secrets/README.md)).
5. **Ouvrir l'entrée** : `WEBHOOK_SOURCES=gitlab` dans `.env`, puis `make prod-webhooks`.
6. **GitLab** > Test > Pipeline events : réponse attendue `200`. Activer ensuite la source.

| Réponse | Cause probable |
|---|---|
| `401` | Secret absent, mal copié, illisible par le conteneur, ou horloge du serveur décalée de plus de 5 min. Raison exacte : `docker compose logs agents-api` |
| `403` | Adresse non reconnue : `X-Forwarded-For` absent, adresse absente de `WEBHOOK_SOURCES`, ou adresses de GitLab changées (`infra/webhooks/gitlab-ips.conf`) |
| `404` | Source absente de `WEBHOOK_SOURCES` |
| `413` / `429` | Message de plus de 5 Mo / trop de messages |
| `422` | Type d'événement non pris en charge |
| `502` / `504` | `agents-api` arrêté ou trop lent |

GitLab suspend un webhook après 4 échecs de suite et le désactive définitivement après 40.
Un test réussi le réactive.

## Remplacer un secret

Tous les 6 mois, et **aussitôt** après une fuite. Un fichier peut contenir deux secrets, un par ligne :

1. Générer le nouveau secret dans l'outil.
2. Le mettre sur la première ligne, garder l'ancien sur la deuxième.
3. Enregistrer dans l'outil, tester.
4. Retirer l'ancien. **Après une fuite** : retirer l'ancien tout de suite, quitte à perdre des messages.

**Bloquer une source immédiatement** : supprimer son fichier. **Tout fermer** : `make prod-webhooks-stop`.

## Brancher les autres outils

Secret : `make webhook-secret`, la même valeur sur le serveur d'IntelliOps et dans l'outil. Une valeur
différente par source. Modèles à copier : `infra/webhooks/outils/`.

| Source | Modèle | Où mettre le secret |
|---|---|---|
| Trivy, ZAP | `trivy-zap.gitlab-ci.yml` (jobs du projet surveillé) | Variables CI `WEBHOOK_SECRET_TRIVY` et `WEBHOOK_SECRET_ZAP`, masquées **et** protégées |
| Jenkins | `Jenkinsfile` | Credentials Jenkins, type « Secret text » |
| Prometheus, Docker, Kubernetes | `alertmanager.yml` | Un fichier par source sur le serveur d'Alertmanager |
| Logs Linux | `fluent-bit.conf` | Variable du service Fluent Bit |
| SonarQube | Interface : Webhooks > Create, URL `https://<domaine>/ingest/sonarqube` | Champ « Secret » |

- **Quel Alertmanager ?** Celui qui surveille l'**application**, pas celui d'IntelliOps. S'il tourne sur un
  autre serveur, il passe par HTTPS comme GitLab : indiquer l'adresse de ce serveur dans `WEBHOOK_SOURCES`.
- **Docker** : pas de connexion à l'API Docker, qui donnerait le contrôle du serveur. Les pannes de
  conteneurs arrivent par les alertes Prometheus portant `source: docker`.
- **Logs** : le modèle n'envoie que les échecs de connexion, jamais tout un journal.

Testé avec les vrais outils : Alertmanager, Fluent Bit. Pas encore : Trivy, ZAP, Jenkins, SonarQube.

### Pour l'équipe IA : ajouter une source

Attacher sa vérification à la nouvelle route, comme pour GitLab (`agents/app/api/ingest.py`) :

```python
verifier_sonarqube = exiger_webhook(Source.SONARQUBE)

@router.post("/sonarqube", dependencies=[Depends(verifier_sonarqube)])
```

Puis la retirer de `SOURCES_SANS_ADAPTER` (`agents/app/api/reception.py`). Rien à changer ailleurs.
