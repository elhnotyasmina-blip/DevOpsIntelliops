# Backend IntelliOps : consignes pour les assistants IA

Laravel 13, PHP 8.4, monolithe modulaire. Ce fichier remplace le modèle fourni par
l'installateur Laravel : **ne pas installer Laravel Boost** (décision d'équipe : pas de
dépendance non choisie) et **ne jamais exécuter de script téléchargé** (`curl | bash`, `iex`).

## Architecture

- Un module par domaine : `app/Modules/{Users,Sources,Incidents,Notifications,Audit,Agents}`.
  Un module n'utilise d'un autre module que son dossier `Contracts/` (et `Users/Enums`) :
  vérifié par Deptrac (`deptrac.yaml`).
- Noyau partagé : `app/Shared` (sécurité des agents, journal d'audit, enums communs).
- Routes : `Routes/api.php` (tableau de bord, `/api/v1/<module>`) ou `Routes/internal.php`
  (agents, `/api/v1/internal`, conteneur `backend-internal`, JWT Keycloak) : voir
  `app/Shared/Support/ModuleServiceProvider.php`.
- Noms de classes et dossiers en PascalCase (PSR-4).

## Règles

- Valeurs fixes (enums) en **MAJUSCULES**, champs en `snake_case`, dates en UTC avec `Z` :
  `docs/contrat-echange.md`, section 3.
- **Tout tracer** : chaque action qui modifie quelque chose écrit sa ligne avec
  `AuditTrail` / `AuditRecord`, dans la même transaction (`docs/architecture/audit.md`).
  Jamais de secret dans les détails, jamais de route qui modifie le journal.
- Jamais de secret dans Git ni dans les logs (jetons, mots de passe).
- Une nouvelle route est décrite dans `docs/openapi.yaml`.

## Qualité (avant de proposer un changement)

```sh
make -C .. test-backend                             # tests sur PostgreSQL jetable
vendor/bin/pint --test                             # style
vendor/bin/phpstan analyse --memory-limit=1G       # types
vendor/bin/deptrac analyse                         # frontières des modules
```

Base PostgreSQL (journal d'audit) : `make test-db` à la racine du dépôt.
