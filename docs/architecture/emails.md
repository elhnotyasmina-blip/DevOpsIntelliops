# Emails : production et staging

Le backend envoie des emails importants : invitations, **mot de passe oublié**, changement de
statut d'un compte. Les agents enverront les notifications d'incidents. Les alertes du
monitoring ont leurs propres règles (`monitoring.md` : production seulement).

| Environnement | Où partent les emails |
|---|---|
| Dev | Mailpit (`http://localhost:8025`), rien ne sort |
| **Production** | Serveur email réel, **obligatoire** : sans `SMTP_HOST` ni `SMTP_FROM`, la production refuse de démarrer, avec un message clair (au lieu de perdre les emails sans bruit). Connexion **chiffrée exigée** (`MAIL_REQUIRE_TLS`) : port 465, ou 587 avec STARTTLS. Sinon, l'envoi est refusé plutôt que de faire passer le mot de passe en clair |
| **Staging** | **Boîte de test** (Mailpit du staging) : backend et agents y envoient **tout**, quel que soit le destinataire, même si le `.env` contient le vrai serveur. Aucun email ne sort du staging |

## La boîte de test du staging

- Garde les 500 derniers emails, en mémoire (perdus au redémarrage), sans jamais les relayer.
- Lecture : `http://127.0.0.1:8025` sur vm-app (tunnel SSH ou VPN, comme Grafana), avec le mot
  de passe de l'équipe (`secrets/mailpit/htpasswd`, voir `secrets/README.md`).
- Durcie : utilisateur `nobody`, lecture seule, aucune capacité Linux, 0,25 CPU et 128 Mo.

```sh
# Tunnel depuis son poste, puis http://localhost:8025
ssh -L 8025:127.0.0.1:8025 <utilisateur>@<vm-app>
```

## Variables (`.env`)

| Variable | Production | Staging |
|---|---|---|
| `SMTP_HOST` | Serveur email (obligatoire) | `mailpit` (doit être renseignée, mais n'est pas utilisée) |
| `SMTP_PORT` | 465 ou 587 (défaut 587) | ignorée |
| `SMTP_FROM` | Adresse d'expédition (obligatoire) | adresse d'expédition visible dans la boîte de test |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Compte d'envoi (mot de passe dans le coffre de secrets) | ignorées |

## Ce que l'équipe cloud doit faire et décider

- Fournir le serveur email de production et un **compte d'envoi dédié** à IntelliOps.
- Staging : créer `secrets/mailpit/htpasswd` sur vm-app, et ne **jamais** donner au staging le
  mot de passe du compte d'envoi.
- Pare-feu : seule la production a besoin de joindre le serveur email (465 ou 587).

Vérifié par `scripts/test-monitoring-vm.sh` (job CI `lint-compose`) : production refusée sans
serveur, chiffrement exigé, aucun service du staging ne reçoit le vrai serveur ni son mot de
passe, boîte de test sur 127.0.0.1 avec mot de passe et sans relais.
