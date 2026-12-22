# ADR 0006 : Sécurité des webhooks des sources

- **Statut** : retenu ; mis en œuvre pour les 9 sources, à relire avec l'équipe IA
- **Date** : 12 décembre 2026
- **Auteure** : Fatine Bendiher (Backend / DevSecOps)
- **Code concerné** : `agents/app/security/webhooks.py`, `infra/webhooks/`, `scripts/send_webhook.py`

## Contexte

Les sources (GitLab, SonarQube, Alertmanager…) envoient leurs événements à l'agent 1 par
Internet ou par le réseau interne. Elles ne savent pas demander un jeton Keycloak (ADR 0004).
Sans contrôle, n'importe qui pourrait envoyer de faux événements et créer de faux incidents.

## Décision

1. **Un secret par source**, jamais partagé : une fuite ne touche qu'une source.
2. **La preuve la plus forte que l'outil sait fournir** :

   | Source | Preuve |
   |---|---|
   | GitLab | Signature *Standard Webhooks* (signing token), horodatée |
   | Jenkins, Trivy, ZAP | Même signature, calculée par `scripts/send_webhook.py` |
   | SonarQube | Signature HMAC-SHA256 du corps |
   | Prometheus, Docker, Kubernetes (par Alertmanager), logs Linux | Jeton `Bearer` |

3. **Fermé par défaut** : une source sans secret valide est refusée (`401`).
4. **Secrets dans des fichiers du serveur** (`secrets/webhooks/<source>`), montés en lecture seule
   dans `agents-api` seulement. Ils sont relus à chaque message : remplacer ou retirer un secret
   agit aussitôt, sans redémarrage.
5. **Entrée publique séparée** (`webhook-gateway`), fermée par défaut : `POST /ingest/<source>`
   seulement, pour les sources choisies (`WEBHOOK_SOURCES`), avec leurs adresses IP autorisées et des
   limites de taille et de débit.
6. **Une source à jeton n'est jamais ouverte à toutes les adresses** : `render.sh` refuse de démarrer.

## Alternatives écartées

- **Secrets en base, gérés dans Paramètres > Sources** : plus pratique, mais vérifier une signature
  exige le secret en clair. Le backend devrait le stocker puis l'envoyer à l'agent 1 : plus
  d'endroits d'où il peut fuir. À revoir en V2.
- **`X-Gitlab-Token`** : le secret voyage dans chaque message et ne protège ni le contenu ni contre
  le rejeu. GitLab le déconseille pour les nouveaux webhooks.
- **Passer par le nginx du frontend** : il aurait fallu le relier au réseau des agents.
- **Socket Docker dans les agents** : équivaut à un accès root au serveur. Les pannes de conteneurs
  passeront par cAdvisor, Prometheus et Alertmanager.

## Conséquences

- Changer un secret demande un accès au serveur.
- HTTPS est assuré par le proxy de l'entreprise, devant `webhook-gateway`.
- **Limite des jetons `Bearer`** : pas de protection contre le rejeu. Réseau interne ou HTTPS
  obligatoire.
- **Limite actuelle** : tant que l'agent 1 n'envoie pas ses événements au backend, désactiver une
  source dans Paramètres > Sources ne bloque pas ses webhooks. Retirer son fichier secret le fait.
