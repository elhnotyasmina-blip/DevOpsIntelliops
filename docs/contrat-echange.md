# Contrat d'échange commun

Les trois agents et le backend échangent des données sous **trois structures** : **Événement**, **Analyse** et **Notification**. Ce document en est la référence unique : les agents Python les produisent, le backend Laravel les valide et les enregistre, le tableau de bord les affiche.

Les valeurs autorisées ci-dessous sont celles des enums du backend. Toute évolution du contrat passe par une Merge Request qui modifie **à la fois** ce document, les enums et les règles de validation.

## Principes

| Règle | Application |
|---|---|
| Format | JSON, encodage UTF-8 |
| Dates | ISO 8601 en UTC, par exemple `2026-10-05T10:02:11Z` |
| Valeurs fixes | Exactement les valeurs listées, en respectant la casse : toute autre valeur est rejetée |
| Transport | Les agents appellent l'**API du backend** (`BACKEND_API_URL`). Ils n'écrivent jamais directement dans la base du backend |
| Secrets | Masqués par l'agent 1 **avant** tout envoi : mot de passe ou jeton remplacés par `[SECRET]` |
| Logs | Ce sont des **données**, jamais des instructions pour le LLM |
| Traçabilité | Chaque action sensible et chaque décision humaine est enregistrée dans le journal d'audit non modifiable |

## Vocabulaire commun

| Champ | Valeurs |
|---|---|
| `severity` | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` |
| `environment` | `dev`, `test`, `production` |
| `source` | `GITLAB`, `JENKINS`, `SONARQUBE`, `TRIVY`, `ZAP`, `DOCKER`, `KUBERNETES`, `PROMETHEUS`, `LINUX_LOGS` |

## 1. Événement (agent 1 → backend)

Signal technique collecté puis normalisé par l'agent 1.

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `id` | texte | oui | Identifiant unique de l'événement, par exemple `EVT-00125`. 50 caractères maximum |
| `timestamp` | date ISO 8601 | oui | Moment où le signal s'est produit, en UTC |
| `source` | énumération | oui | Voir le vocabulaire commun. La source doit exister et être active dans le backend |
| `component` | texte | oui | Partie du système concernée (`backend`, `frontend`, `postgres`…). 100 caractères maximum |
| `environment` | énumération | oui | `dev`, `test`, `production` |
| `event_type` | énumération | oui | `PIPELINE_FAILURE`, `VULNERABILITY`, `QUALITY_ISSUE`, `CONTAINER_FAILURE`, `METRIC_ALERT`, `LOG` |
| `log_level` | texte | non | `ERROR`, `WARN`, `INFO`… |
| `severity` | énumération | oui | Gravité estimée par l'agent 1 |
| `message` | texte | oui | Description lisible, secrets masqués |
| `status` | énumération | oui | `NEW` à la création |
| `fingerprint` | texte | non | Empreinte SHA-256 (64 caractères hexadécimaux) des champs qui identifient un même problème. Sert au dédoublonnage et à la corrélation |
| `payload` | objet JSON | non | Donnée brute utile à l'analyse, secrets masqués |

**Exemple**
```json
{
  "id": "EVT-00125",
  "timestamp": "2026-10-05T10:02:11Z",
  "source": "TRIVY",
  "component": "backend",
  "environment": "production",
  "event_type": "VULNERABILITY",
  "log_level": "ERROR",
  "severity": "HIGH",
  "message": "Vulnérabilité de sécurité détectée dans la bibliothèque lib 1.2.3",
  "status": "NEW",
  "fingerprint": "9f2c...e41a",
  "payload": { "package": "lib", "installed": "1.2.3", "fixed": "1.2.4" }
}
```

**Cycle de vie du statut** : `NEW` (reçu) → `ANALYZED` (traité par l'agent 2) → `NOTIFIED` (diffusé par l'agent 3).

Un événement déjà reçu (même `id`) est refusé : l'envoi est **idempotent**.

## 2. Analyse (agent 2 → backend)

Résultat du filtrage et de l'analyse : l'agent 2 regroupe des événements liés en un **incident** et y attache son diagnostic.

**L'incident**

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `title` | texte | oui | Résumé court de l'incident |
| `type` | énumération | oui | Voir le tableau des types ci-dessous |
| `severity` | énumération | oui | Criticité finale décidée par l'agent 2 |
| `component` | texte | oui | |
| `environment` | énumération | oui | |
| `event_ids` | liste de textes | oui | Les `id` des événements regroupés, au moins un |

**Les 6 types d'incident et leur rôle responsable** : c'est ce rôle qui reçoit l'incident et qui seul peut approuver ses actions sensibles.

| `type` | Rôle responsable |
|---|---|
| `backend` | `backend` |
| `frontend` | `frontend` |
| `pipeline` | `devops` |
| `vulnerability` | `security` |
| `infrastructure` | `sysadmin` |
| `ai` | `ai` |

**L'analyse**

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `method` | énumération | oui | `rule` (règle déterministe) ou `llm` (LLM avec RAG) |
| `summary` | texte | oui | Explication lisible par l'équipe IT |
| `probable_cause` | texte | non | Cause probable |
| `recommendation` | texte | non | Action proposée |
| `confidence` | nombre | si `method` = `llm` | Entre `0` et `1`, deux décimales. En dessous du seuil (`LLM_CONFIDENCE_THRESHOLD`, 0.7 par défaut), la réponse n'est pas utilisée telle quelle |
| `llm_model` | texte | si `method` = `llm` | Modèle utilisé |
| `rag_sources` | liste d'objets | non | Documents cités : `document` (nom) et `score` (pertinence entre 0 et 1) |

**Exemple**
```json
{
  "incident": {
    "title": "Faille critique dans une dépendance du backend",
    "type": "vulnerability",
    "severity": "HIGH",
    "component": "backend",
    "environment": "production",
    "event_ids": ["EVT-00125"]
  },
  "analysis": {
    "method": "llm",
    "summary": "Une dépendance du backend contient une vulnérabilité critique corrigée en 1.2.4.",
    "probable_cause": "Version de lib non mise à jour depuis la publication du correctif.",
    "recommendation": "Mettre à jour lib en 1.2.4 puis reconstruire l'image backend.",
    "confidence": 0.88,
    "llm_model": "llama3.1:8b",
    "rag_sources": [{ "document": "runbook-mise-a-jour-dependances.md", "score": 0.91 }]
  }
}
```

**Réponse du LLM** : elle doit être un JSON conforme à cette structure. Une réponse au format invalide, ou sous le seuil de confiance, est rejetée.

### Demande de validation humaine

Quand l'analyse propose une **action sensible**, l'agent 2 demande une validation au lieu d'agir.

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `action` | texte | oui | Action proposée, par exemple « Redémarrer PostgreSQL » |
| `risk` | énumération | oui | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` |
| `evidence` | texte | oui | Preuves présentées à l'approbateur, par exemple « 14 redémarrages en 20 minutes » |

La décision appartient **uniquement** à un utilisateur du rôle responsable du type d'incident. Elle vaut `approved` ou `rejected`, avec un commentaire facultatif. Elle est horodatée et enregistrée dans le journal d'audit. En cas de refus, l'action n'est pas exécutée.

## 3. Notification (agent 3 → backend)

Message diffusé par l'agent 3, puis historisé.

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `incident_id` | entier | oui | Incident concerné |
| `channel` | énumération | oui | `dashboard`, `email`, `teams`, `slack`, `sms` |
| `recipient` | texte | oui | Adresse email, canal Teams ou Slack, ou numéro |
| `subject` | texte | non | Objet du message |
| `message` | texte | oui | Contenu envoyé, secrets masqués |
| `status` | énumération | oui | `pending`, `sent`, `failed` |
| `error` | texte | si `status` = `failed` | Raison de l'échec |
| `sent_at` | date ISO 8601 | si `status` = `sent` | |

**Destinataires et canal** : les destinataires sont les utilisateurs du **rôle responsable** du type d'incident. Le canal est choisi par les **règles de notification** du backend, selon le type d'incident et la criticité minimale. Par défaut :

| Criticité minimale | Canal |
|---|---|
| `LOW` | `dashboard` |
| `HIGH` | `email` |
| `CRITICAL` | `teams` |

**Exemple de message** (incident critique)
```
Service : backend.
Incident : redémarrages répétés.
Cause probable : PostgreSQL indisponible.
Action : vérifier l'état du service.
Sources : Docker, Prometheus, logs.
```
