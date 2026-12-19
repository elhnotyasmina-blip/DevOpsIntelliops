# Contrôle d'accès basé sur les rôles (RBAC)

**Authentification** (qui est connecté ?) : API `auth` du module Users, session Sanctum.
**Autorisation** (qu'a-t-il le droit de faire ?) : ce document.

## Rôles et espaces

| Rôle | Espace | Type d'incident dont il est responsable |
|---|---|---|
| `ADMIN` | **Espace administrateur** : voit tout, administre la plateforme (utilisateurs, sources, règles, audit) | Aucun : il n'approuve jamais une action sensible |
| `BACKEND` | Espace du groupe IT | `BACKEND` |
| `FRONTEND` | Espace du groupe IT | `FRONTEND` |
| `DEVOPS` | Espace du groupe IT | `PIPELINE` |
| `SECURITY` | Espace du groupe IT | `VULNERABILITY` |
| `SYSADMIN` | Espace du groupe IT | `INFRASTRUCTURE` |
| `AI` | Espace du groupe IT | `AI` |

Chaque membre du groupe IT ne voit **que les incidents de son espace** : ceux du type dont son rôle est responsable.
Un nouvel utilisateur n'a **aucun rôle**, donc aucun droit, tant qu'un administrateur ne lui en attribue pas un (moindre privilège).

## Matrice des droits

| Action | admin | Membre du groupe IT | Sans rôle |
|---|---|---|---|
| Se connecter, voir son propre profil | ✅ | ✅ | ✅ |
| Changer son nom et son mot de passe (Paramètres > Mon compte) | ✅ | ✅ | ✅ |
| Voir les incidents, leurs analyses et leurs demandes de validation | ✅ tous | ✅ uniquement **son espace** | ❌ |
| Voir l'historique des notifications | ✅ tout | ✅ uniquement **ce qui lui a été envoyé** | ❌ |
| Voir le détail technique d'un envoi (adresse du destinataire, nombre d'essais, erreur) | ✅ | ❌ | ❌ |
| Marquer une notification comme lue | ❌ (il supervise, il n'est pas le destinataire) | ✅ uniquement **ce qui lui a été envoyé** | ❌ |
| Voir la liste brute des événements (toutes sources) | ✅ | ❌ (il les voit à travers les incidents de son espace) | ❌ |
| Voir les sources et les paramètres IA (modèle, seuils, politiques verrouillées) | ✅ | ✅ (lecture) | ❌ |
| Changer le statut d'un incident (pris en charge, résolu, clos, rouvert : voir [`incidents.md`](incidents.md)) | ✅ | ✅ uniquement son espace | ❌ |
| **Approuver ou refuser une action sensible** | ❌ | ✅ uniquement son espace, une seule fois (demande en attente) | ❌ |
| Gérer les utilisateurs et attribuer les rôles | ✅ sauf sur son propre compte | ❌ | ❌ |
| Gérer les sources | ✅ | ❌ | ❌ |
| Choisir le fournisseur du LLM, Ollama ou OpenAI (Paramètres > IA, mot de passe redemandé) | ✅ | ❌ | ❌ |
| Tester la connexion au LLM (Paramètres > IA) | ✅ | ❌ | ❌ |
| Modifier un autre réglage de l'IA (adresse, modèle, clé, seuils) | ❌ (`.env` ou équipe IA, par merge request) | ❌ | ❌ |
| Consulter le journal d'audit (lecture seule, consultation elle-même tracée) | ✅ | ❌ | ❌ |
| Modifier ou supprimer une ligne du journal d'audit | ❌ | ❌ | ❌ |

**Principes appliqués**
- **Moindre privilège** : sans rôle, aucun droit ; chaque membre du groupe IT ne voit que son espace.
- **Séparation des responsabilités** : l'administrateur supervise et gère la plateforme, mais n'autorise pas les actions techniques ; il ne peut pas modifier son propre rôle ni supprimer son propre compte.
- **Responsabilité par type** : seul le rôle responsable d'un type d'incident voit ses incidents et décide de leurs actions sensibles.

## Implémentation

| Élément | Emplacement |
|---|---|
| Rôles | `Users/Enums/Role.php`, colonne `users.role` |
| Lien type d'incident ↔ rôle | `Incidents/Contracts/Enums/IncidentType` : `responsibleRole()` et `forRole()` |
| Contrat entre modules | `Users/Contracts/HasRole.php` : les policies reçoivent ce contrat, jamais le modèle `User` (frontière Deptrac) |
| Règle pour **un** élément | Policies : `Users/Policies/UserPolicy`, `Sources/Policies/{Source,Event}Policy`, `Incidents/Policies/{Incident,Approval}Policy`, `Notifications/Policies/NotificationLogPolicy` |
| Règle pour une **liste** | Filtres `visibleTo($user)` : `Incident`, `Approval`, `NotificationLog` |
| Gate | `view-audit` (journal d'audit), déclarée dans `UsersServiceProvider`, appliquée aux routes `GET /api/v1/audit/...` du module `Audit` (`can:view-audit`). Aucune route ne modifie le journal, et PostgreSQL le refuse à tout le monde : voir [`audit.md`](audit.md) |
| Enregistrement | Chaque module déclare `policies()` et `gates()` dans son provider (`ModuleServiceProvider`) |
| Tests | `tests/Feature/RbacMatrixTest.php` (la matrice), `tests/Feature/RbacSpacesTest.php` (les listes filtrées en base) |

## Utilisation dans une API

Un refus renvoie `403 Forbidden`.

```php
// Un element precis : la policy decide
$this->authorize('view', $incident);
$this->authorize('decide', $approval);
$this->authorize('create', Source::class);
Gate::authorize('view-audit');

// Une liste : la policy autorise l'acces, le filtre limite le contenu a l'espace de l'utilisateur
$this->authorize('viewAny', Incident::class);
$incidents = Incident::visibleTo($request->user())->latest()->paginate();
```

**Règle à respecter dans chaque API** : une liste d'incidents, de demandes de validation ou de notifications passe **toujours** par `visibleTo($user)`. Sans ce filtre, un membre du groupe IT verrait les incidents des autres espaces.
