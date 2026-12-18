# Premier administrateur

À l'installation, la base de production (ou de staging) ne contient **aucun compte**. Les
comptes de démonstration y sont interdits (`DatabaseSeeder`, `APP_ENV=production`). Le premier
administrateur est donc **invité depuis le serveur** :

```sh
docker compose exec backend php artisan users:invite-admin admin@entreprise.com "Prénom Nom"
```

Ensuite, c'est le circuit normal : la personne reçoit l'email d'invitation, clique sur le lien
(valable 24 heures) et **choisit elle-même son mot de passe**. Elle invite ensuite les autres
depuis l'application (Paramètres > Utilisateurs).

## Règles

| Règle | Pourquoi |
|---|---|
| Aucun mot de passe dans la commande, le `.env` ou les journaux | Seule la personne connaît son mot de passe |
| **Refusée si un administrateur actif existe** | Sert seulement à l'installation, ou au secours si plus aucun administrateur n'est actif. Quelqu'un qui a accès au serveur ne peut pas s'ajouter des administrateurs en silence |
| Lancée depuis le serveur seulement | Aucune route web : rien n'est exposé sur Internet |
| Tracée dans le journal d'audit | `USER_CREATED` (ou `USER_INVITATION_RESENT`), acteur `SYSTEM`, `origin: CONSOLE` |
| Le lien n'est **jamais affiché** | C'est un secret. Si l'email ne part pas, la commande le dit : corriger le serveur email, puis relancer la même commande (nouveau lien, l'ancien ne marche plus) |

Les liens des emails commencent par `BACKEND_APP_URL` (obligatoire en production) :
`https://<EDGE_APP_DOMAINE>`, ou le nom du staging. Sans elle, la production refuse de démarrer.

En staging, l'email arrive dans la boîte de test (`emails.md`).

## Ce que l'équipe cloud doit faire

Après la **première** installation de chaque environnement (migrations terminées), lancer la
commande une fois, avec l'email de la personne choisie comme premier administrateur (variable
non secrète de l'inventaire). La relancer ensuite ne fait rien tant qu'un administrateur est
actif (code de sortie 1, message clair).

Code : `backend/app/Modules/Users/Console/InviteFirstAdminCommand.php`,
`Services/FirstAdminInvitationService.php`, tests `InviteFirstAdminCommandTest`.
