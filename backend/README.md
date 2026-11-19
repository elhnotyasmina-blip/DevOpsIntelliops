# IntelliOps — Backend

API Laravel **13** (PHP 8.4) organisée en **monolithe modulaire** : une seule application
déployée, découpée en modules métier isolés qui ne communiquent que par contrats.

## Arborescence

```
backend/
├── app/
│   ├── Modules/                    # un dossier = un module métier
│   │   ├── Users/
│   │   ├── Sources/
│   │   ├── Incidents/
│   │   └── Notifications/
│   ├── Shared/                     # noyau technique commun (aucune logique métier)
│   │   ├── Audit/
│   │   ├── Http/{Controllers,Middleware}/
│   │   ├── Metrics/
│   │   ├── Security/
│   │   └── Support/                # ModuleServiceProvider (base des providers de module)
│   └── Providers/AppServiceProvider.php
├── bootstrap/providers.php         # enregistrement des providers de module
├── config/
├── database/
│   ├── migrations/                 # tables techniques du framework (cache, jobs)
│   └── seeders/DatabaseSeeder.php  # orchestre les seeders des modules
├── docker/  docs/{adr,api}/  routes/console.php
└── tests/{Unit,Feature,Architecture}/   # tests transverses
```

### Structure d'un module

```
app/Modules/Incidents/
├── Contracts/          # PUBLIC : interfaces, DTO, événements — seule partie visible des autres modules
├── Database/{Migrations,Factories,Seeders}/
├── Http/
│   ├── Controllers/{Api,Internal}/   # Api = clients externes, Internal = services internes (ex. Python)
│   ├── Requests/
│   └── Resources/
├── Models/  Policies/  Services/  Repositories/  Jobs/  Listeners/ ...
├── Providers/IncidentsServiceProvider.php
├── Routes/api.php      # servi sous /api/v1
└── Tests/{Unit,Feature,Contract}/
```

`ModuleServiceProvider` charge automatiquement `Database/Migrations/` et `Routes/api.php`
(préfixe `/api/v1`, middleware `api`) de chaque module.

## Règle de dépendance

Un module n'utilise d'un autre module **que** son dossier `Contracts/` (et `Users/Enums`).
Tout le monde peut utiliser `Shared/` ; `Shared/` ne dépend d'aucun module.

```
Users ◄── Sources ◄── Incidents ◄── Notifications      (via Contracts uniquement)
```

Cette règle est vérifiée par Deptrac (`deptrac.yaml`).

## Ajouter un module

1. Créer `app/Modules/<Nom>/` avec la structure ci-dessus.
2. Créer `Providers/<Nom>ServiceProvider.php` qui étend `App\Shared\Support\ModuleServiceProvider`.
3. L'ajouter dans `bootstrap/providers.php`.
4. Déclarer ses couches (`<Nom>Contracts` et `<Nom>`) et ses dépendances dans `deptrac.yaml`.

## Qualité

```sh
php artisan test                 # Unit, Feature et tests des modules
vendor/bin/deptrac analyse       # frontières entre modules
vendor/bin/phpstan analyse       # analyse statique (niveau 6)
vendor/bin/pint --test           # style de code
```

## Docker

`Dockerfile` multi-stage, mêmes cibles que les autres composants (voir le README racine) :
`development` (outils de dev, code monté par Compose), `test` (Pint, PHPStan, Deptrac, PHPUnit
avec couverture dans `/reports`), `production` (cible par défaut, non-root, sans dépendances
de dev ni tests).

Base PostgreSQL : rôle `backend`, schéma `backend` (`DB_SCHEMA`), dans la base commune du projet.
