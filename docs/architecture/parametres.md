# Paramètres de la plateforme

**Règle** : chaque réglage a **un seul endroit** et **un seul responsable**. Ce qui touche à la
sécurité ne se change jamais depuis l'écran : une session d'administrateur volée ne doit pas
suffire à désactiver une protection ou à lire un secret.

## Les 4 familles de réglages

| Famille | Exemples | Où | Qui la change | Dans l'écran « Paramètres » ? |
|---|---|---|---|---|
| **Secrets et infrastructure** | Mots de passe des bases, secrets Keycloak, `APP_KEY`, adresses du LLM et du serveur email | `.env` du serveur | DevOps, au déploiement | ❌ Jamais |
| **Règles fixées dans le code** | Liste des rôles, types d'incident, gravités, canaux ; expiration d'une approbation (**30 min**, `config/incidents.php`) ; durée des jetons d'agent ; limites de tentatives ; conservation de l'audit (ADR 0005) | Code et `config/`, dans Git | L'équipe, par merge request relue | ❌ Non |
| **Réglages de la plateforme** | Sources surveillées, règles de notification | Base de données | L'administrateur | ✅ Admin (lecture pour les membres) |
| **Mon compte** | Son nom, son mot de passe | Base de données | Chaque utilisateur, pour lui-même | ✅ Tout le monde |

La **gestion des utilisateurs** (inviter, rôles, désactiver) n'est pas dans « Paramètres » :
c'est une page séparée de l'espace administrateur, avec sa propre API.

Il n'y a **pas de préférences de notification par utilisateur** : l'administrateur décide pour
tout le monde, par type d'incident et par gravité.

**Canaux** : seulement ceux que l'agent 3 sait envoyer (`DASHBOARD`, `EMAIL`, `TEAMS`), pour qu'une
règle ne puisse pas échouer à chaque envoi. Un nouveau canal s'ajoute dans `Notifications/Enums/Channel.php`
le jour où l'agent 3 le prend en charge.

**Canal de secours** : pour un incident `CRITICAL`, si le canal prévu échoue, l'agent 3 bascule
sur un canal de secours. C'est une règle technique de l'agent (famille 2, dans son code), pas un
réglage de l'administrateur. L'historique des notifications l'affiche avec le statut `FALLBACK_SENT`.

## Ce que chaque espace voit

```
                Mon compte   Sources   Règles de notification
ADMIN           modifier     modifier  modifier
Membre IT       modifier     lire      lire
Sans rôle       modifier     -         -
```

## Les routes

Détail complet (corps, réponses, erreurs) : `docs/openapi.yaml`, tags `Settings` et `Meta`.

| Route | Qui | Audit |
|---|---|---|
| `PATCH /api/v1/users/me` | Tout utilisateur connecté : son **nom** seulement | `PROFILE_UPDATED` |
| `PUT /api/v1/users/me/password` | Tout utilisateur connecté : mot de passe actuel obligatoire, ses autres sessions fermées | `PASSWORD_CHANGED`, `PASSWORD_CHANGE_FAILED` |
| `GET /api/v1/sources`, `GET /api/v1/sources/{id}` | Tout rôle | — |
| `POST /api/v1/sources` | Admin : une source par type d'outil, **inactive** à la création | `SOURCE_CREATED` |
| `PATCH /api/v1/sources/{id}` | Admin : nom, activer ou mettre en pause ; le type ne change pas | `SOURCE_UPDATED` |
| `DELETE /api/v1/sources/{id}` | Admin : seulement une source **sans événement** (sinon `409` : la désactiver) | `SOURCE_DELETED` |
| `GET /api/v1/notifications/rules` | Tout rôle | — |
| `POST`, `PATCH`, `DELETE /api/v1/notifications/rules/...` | Admin : une seule règle par type d'incident (ou « tous les types ») et par canal | `NOTIFICATION_RULE_CREATED`, `_UPDATED`, `_DELETED` |
| `GET /api/v1/meta/enums` | Tout utilisateur connecté : listes officielles (rôles, types d'incident, gravités, canaux, types de source) | — |

## Règles communes

1. **Une table par sujet** (`sources`, `notification_rules`, `users`), avec des colonnes typées
   et validées : pas de table « fourre-tout » clé / valeur.
2. **Toute modification est tracée** dans le journal d'audit, dans la même transaction : pas de
   changement sans sa ligne (`docs/architecture/audit.md`).
3. **Valeurs par défaut sûres** : un nouvel utilisateur n'a aucun rôle, une nouvelle source est
   inactive.
4. **Un secret n'est jamais renvoyé** par l'API.
5. **Le frontend n'écrit aucune liste en dur** : il lit `GET /api/v1/meta/enums`. Un module
   publie ses listes dans son provider (`publicEnums()`), le backend reste la seule source.
6. **Un seul format de mot de passe** pour la réinitialisation et le changement : au moins
   12 caractères, avec des lettres et des chiffres (`UsersServiceProvider`).

## Encore à décider

- **Secret de webhook des sources** (l'outil prouve qu'il est bien lui en envoyant une alerte) :
  qui le garde et le vérifie, avec l'équipe IA, puisque l'agent 1 reçoit les webhooks.
