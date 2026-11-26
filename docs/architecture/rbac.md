# Contrôle d'accès basé sur les rôles (RBAC)

**Authentification** (qui est connecté ?) : API `auth` du module Users, session Sanctum.
**Autorisation** (qu'a-t-il le droit de faire ?) : ce document.

## Rôles

| Rôle | Fonction | Type d'incident dont il est responsable |
|---|---|---|
| `admin` | Administre la plateforme (utilisateurs, sources, règles) | Aucun : il n'approuve jamais une action sensible |
| `backend` | Responsable backend | `backend` |
| `frontend` | Responsable frontend | `frontend` |
| `devops` | Responsable CI/CD | `pipeline` |
| `security` | Responsable sécurité | `vulnerability` |
| `sysadmin` | Responsable infrastructure | `infrastructure` |
| `ai` | Responsable agents, LLM, RAG | `ai` |

Un nouvel utilisateur n'a **aucun rôle**, donc aucun droit, tant qu'un administrateur ne lui en attribue pas un (moindre privilège).

## Matrice des droits

| Action | admin | Rôle responsable | Sans rôle |
|---|---|---|---|
| Se connecter | ✅ | ✅ | ✅ |
| Voir son propre profil | ✅ | ✅ | ✅ |
| Voir le tableau de bord, les incidents, les événements, les analyses | ✅ | ✅ (tous les types : pas de travail en silo) | ❌ |
| Voir les sources, les règles et l'historique des notifications | ✅ | ✅ | ❌ |
| Changer le statut d'un incident | ✅ | ✅ uniquement son type | ❌ |
| **Approuver ou refuser une action sensible** | ❌ | ✅ uniquement son type, une seule fois (demande en attente) | ❌ |
| Gérer les utilisateurs et attribuer les rôles | ✅ sauf sur son propre compte | ❌ | ❌ |
| Gérer les sources et les règles de notification | ✅ | ❌ | ❌ |
| Consulter le journal d'audit | ✅ | ❌ | ❌ |

**Principes appliqués**
- **Moindre privilège** : sans rôle, aucun droit.
- **Séparation des responsabilités** : l'administrateur gère la plateforme mais n'autorise pas les actions techniques ; il ne peut pas modifier son propre rôle ni supprimer son propre compte.
- **Responsabilité par type** : seul le rôle responsable d'un type d'incident décide de ses actions sensibles.

## Implémentation

| Élément | Emplacement |
|---|---|
| Rôles | `Users/Enums/Role.php`, colonne `users.role` |
| Lien type d'incident → rôle responsable | `Incidents/Contracts/Enums/IncidentType::responsibleRole()` |
| Contrat entre modules | `Users/Contracts/HasRole.php` : les policies reçoivent ce contrat, jamais le modèle `User` (frontière Deptrac) |
| Policies | `Users/Policies/UserPolicy`, `Sources/Policies/{Source,Event}Policy`, `Incidents/Policies/{Incident,Approval}Policy`, `Notifications/Policies/{NotificationRule,NotificationLog}Policy` |
| Gate | `view-audit` (journal d'audit), déclarée dans `UsersServiceProvider` |
| Enregistrement | Chaque module déclare `policies()` et `gates()` dans son provider (`ModuleServiceProvider`) |
| Tests | `tests/Feature/RbacMatrixTest.php` : la matrice ci-dessus, via le vrai système d'autorisation de Laravel |

**Dans une API**, le contrôleur applique la règle en une ligne ; un refus renvoie `403 Forbidden` :
```php
$this->authorize('decide', $approval);       // approuver ou refuser
$this->authorize('create', Source::class);   // créer une source
Gate::authorize('view-audit');               // consulter le journal d'audit
```

## À valider par l'équipe

1. Un responsable voit-il les incidents **de tous les types** (choix actuel) ou seulement les siens ?
2. Le journal d'audit reste-t-il réservé à l'administrateur (choix actuel), ou chaque responsable peut-il consulter ses propres décisions ?
