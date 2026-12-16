# ADR 0004 : Authentification des agents par Keycloak

- **Statut** : retenu, modifiable (voir « Choix modifiables » en fin de document)
- **Date** : 30 novembre 2026
- **Auteure** : Fatine Bendiher (Backend / DevSecOps)
- **Code** : `backend/app/Shared/Security/`, `backend/app/Shared/Http/Middleware/VerifyAgentJwt.php`, `infra/keycloak/`

## Contexte

Les agents Python envoient leurs messages au backend par les routes internes
(`/api/v1/internal/...`, contrat d'échange). Ces routes permettent de créer des
événements, et plus tard des incidents et des demandes d'approbation : un appel
falsifié pourrait déclencher une fausse alerte ou proposer une action dangereuse.

Ce qui est déjà en place :

- les routes internes sont servies par un conteneur dédié, `backend-internal`,
  joignable seulement sur le réseau `backend-net` : ni le frontend ni Internet ne
  l'atteignent ;
- le middleware `agent.jwt` contrôle les droits de chaque route (`401` si l'agent
  n'est pas reconnu, `403` s'il n'a pas le droit). Il délègue la reconnaissance de
  l'agent à une interface, `AgentAuthenticator`, dont la version actuelle
  (`DenyAllAgentAuthenticator`) ne reconnaît personne : fermé par défaut.

Il reste à choisir **comment reconnaître un agent**. Besoins :

1. des jetons à **durée de vie courte**, pour qu'un jeton volé ne serve pas longtemps ;
2. la **rotation des clés** et la **révocation** sans intervention manuelle des deux côtés ;
3. **aucun secret partagé** à garder synchronisé entre le backend et les agents ;
4. un **droit par route** (`events:write`, puis `incidents:write`…) ;
5. préparer l'authentification centralisée par JWT prévue en V2 (dossier
   d'architecture, section 16.1).

## Décision

1. **Keycloak** distribue les jetons des agents, avec le flux OAuth2
   « client credentials » (authentification d'un service, sans humain).
2. **Configuration écrite dans un fichier** (`infra/keycloak/realm-intelliops.json`),
   importée au démarrage : royaume `intelliops`, audience `intelliops-backend`, jetons
   de **5 minutes**, signés en **RS256**. Aucun réglage fait à la main dans l'interface.
3. **Une identité Keycloak par agent** (clients confidentiels, seul le flux « client
   credentials » est autorisé), chacune avec **ses seuls droits**, déduits du diagramme
   de séquence général :

   | Identité | Droits |
   |---|---|
   | `intelliops-agent-extraction` (agent 1) | `events:write` |
   | `intelliops-agent-analysis` (agent 2) | `events:ignore`, `incidents:write` |
   | `intelliops-agent-notification` (agent 3) | `recipients:read`, `notifications:write` |
   | `intelliops-orchestrator` (orchestrateur LangGraph) | `approvals:write`, `actions:report` |

   Le cahier des charges définit trois agents aux rôles distincts : une identité
   unique ne permettrait ni de savoir **quel agent** a agi (journal d'audit), ni
   d'empêcher un agent de faire le travail d'un autre (moindre privilège). Le détail
   des routes est dans le contrat d'échange, section 4.

   L'**orchestrateur** a sa propre identité : c'est lui qui déclenche les demandes
   d'approbation et rend compte des actions. Donner ces droits à l'agent 2 lui
   permettrait d'analyser **et** de déclencher une action seul, et l'audit ne
   distinguerait plus l'analyse de la décision d'agir.
4. Le backend **vérifie les JWT lui-même**, avec les **clés publiques** de Keycloak
   (adresse JWKS), mises en cache et rechargées seulement si une clé inconnue
   apparaît. Vérifications : algorithme RS256 uniquement, signature, émetteur,
   audience, expiration (tolérance de 30 secondes), client. Le backend ne détient
   **aucun secret**.
5. Seule la **reconnaissance** change dans le backend : une classe
   `KeycloakAgentAuthenticator` remplace `DenyAllAgentAuthenticator`. Le middleware,
   les routes et leurs tests restent identiques.
6. Keycloak est sur `backend-net` seulement. Sa console d'administration n'est
   jamais exposée en production ; en développement, seulement sur `127.0.0.1`.
   Version **26.8.2**, épinglée avec son empreinte (`sha256`) : une image remplacée
   est refusée par Docker.
7. **Base de données séparée en production** : un PostgreSQL dédié (`keycloak-db`),
   distinct de la base de l'application, sur un réseau à part (`keycloak-db-net`,
   sans sortie) que seul Keycloak rejoint. Une panne, une restauration ou une
   compromission de la base de l'application ne touche pas les identités des agents,
   et inversement. En développement, Keycloak utilise sa base intégrée.
8. En production, les secrets des quatre identités (`AGENT_EXTRACTION_SECRET`,
   `AGENT_ANALYSIS_SECRET`, `AGENT_NOTIFICATION_SECRET`, `ORCHESTRATOR_SECRET`), le mot
   de passe administrateur et celui de la base Keycloak sont **obligatoires** : Docker
   refuse de démarrer sans eux. En développement, des valeurs par défaut évitent toute
   configuration manuelle.
9. **Sens inverse** (message C : le backend transmet une décision humaine à
   l'orchestrateur) : même principe, avec un client `intelliops-backend` et le droit
   `decisions:write`, vérifiés par l'API des agents. À mettre en place avec le message C.

## Alternatives écartées

- **Jeton partagé** dans `.env`, comparé par le backend : simple, mais sans
  expiration, à changer à la main des deux côtés en même temps, et le backend
  détient le secret.
- **JWT signés par les agents eux-mêmes** : les agents détiennent la clé de
  signature ; si elle fuite, on peut fabriquer n'importe quel jeton, avec n'importe
  quels droits. Pas de vraie expiration contrôlée.
- **Interroger Keycloak à chaque requête** (introspection) : révocation immédiate,
  mais un appel réseau par requête, et plus aucune requête ne passe si Keycloak
  tombe. Avec des jetons de 5 minutes, la vérification locale suffit.
- **Vault seul** : range et distribue les secrets, mais ne fabrique pas de jetons
  d'accès pour l'API. Il pourra compléter Keycloak plus tard.

## Conséquences

- Un service de plus dans Docker Compose (mémoire et temps de démarrage en plus sur
  chaque poste), et en production un second PostgreSQL à surveiller et à **sauvegarder**
  (volume `keycloak_pgdata`). Premier démarrage en production : environ 3 minutes.
- Une dépendance de plus dans le backend : `firebase/php-jwt`, version épinglée,
  scannée par Trivy et suivie par Renovate.
- Si Keycloak est indisponible, les agents ne peuvent pas obtenir de nouveau jeton :
  la boîte d'envoi des agents garde les messages, mais les alertes sont retardées.
- Équipe IA : chaque agent (et l'orchestrateur) obtient **son propre** jeton auprès
  de Keycloak, le garde jusqu'à environ 30 secondes avant son expiration, puis le
  renouvelle ; en cas de `401`, il redemande un jeton une seule fois.
- Chaque route interne déclare son droit (`agent.jwt:incidents:write`…), donné à
  une seule identité dans le fichier du royaume.
- **Limite connue (V1)** : les quatre identités tournent dans le même service
  Python, donc leurs secrets sont dans le même conteneur. La séparation protège
  contre les erreurs et les dérives d'un agent (bug, log piégé) et donne une
  traçabilité exacte ; la séparation complète viendra avec les services séparés
  de la V2.
- La V2 pourra réutiliser Keycloak pour l'authentification centralisée.

## Choix modifiables

Ces choix sont ceux retenus aujourd'hui. Ils peuvent changer : modifier le fichier
indiqué, puis mettre à jour cet ADR.

| Choix | Valeur actuelle | Où le changer |
|---|---|---|
| Durée de vie des jetons | 5 minutes | `infra/keycloak/realm-intelliops.json` |
| Version de Keycloak | 26.8.2, épinglée avec son empreinte | `docker-compose.yml` (ligne `image:`) |
| Base de données de Keycloak en production | PostgreSQL séparé, `keycloak-db` | `docker-compose.prod.yml` |
| Identité de l'orchestrateur | Propre identité, `intelliops-orchestrator` | `infra/keycloak/realm-intelliops.json`, `docker-compose*.yml`, `config/services.php` |
| Lecture des mesures métier par Prometheus | Propre identité, `intelliops-prometheus`, droit `metrics:read` seulement (`docs/architecture/monitoring.md`) | `infra/keycloak/realm-intelliops.json`, `docker-compose*.yml`, `config/services.php`, `monitoring/prometheus/prometheus.yml` |
