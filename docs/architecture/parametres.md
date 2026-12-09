# Paramètres de la plateforme

**Règle** : chaque réglage a **un seul endroit** et **un seul responsable**. Ce qui touche à la
sécurité ne se change jamais depuis l'écran : une session d'administrateur volée ne doit pas
suffire à désactiver une protection ou à lire un secret.

## Les 4 familles de réglages

| Famille | Exemples | Où | Qui la change | Dans l'écran « Paramètres » ? |
|---|---|---|---|---|
| **Secrets et infrastructure** | Mots de passe des bases, secrets Keycloak, `APP_KEY`, adresses du LLM et du serveur email | `.env` du serveur | DevOps, au déploiement | ❌ Jamais |
| **Règles fixées dans le code** | Liste des rôles, types d'incident, gravités, canaux ; expiration d'une approbation (**30 min**, `config/incidents.php`) ; durée des jetons d'agent ; limites de tentatives ; conservation de l'audit (ADR 0005) ; **seuils de l'IA** et **routage des notifications** (configuration et code des agents) | Code et `config/`, dans Git | L'équipe (l'équipe IA pour les agents), par merge request relue | 👁️ Seuils de l'IA et politiques verrouillées : **lecture seule** |
| **Réglages de la plateforme** | Sources surveillées ; **fournisseur du LLM** (Ollama ou OpenAI) | Base de données | L'administrateur | ✅ Admin (lecture pour les membres) |
| **Mon compte** | Son nom, son mot de passe | Base de données | Chaque utilisateur, pour lui-même | ✅ Tout le monde |

La **gestion des utilisateurs** (inviter, rôles, désactiver) n'est pas dans « Paramètres » :
c'est une page séparée de l'espace administrateur, avec sa propre API.

**Notifications : l'agent 3 décide** (décision du 8 décembre 2026). Il choisit lui-même le canal
et les destinataires (son routage, dans son code). Il n'y a donc **ni règles de notification
réglables par l'administrateur, ni préférences par utilisateur** : une règle que l'agent 3 ne
lirait pas donnerait l'illusion d'un réglage. Le backend garde seulement l'**historique** des envois.

**Canaux** : seulement ceux que l'agent 3 sait envoyer (`DASHBOARD`, `EMAIL`, `TEAMS`), pour qu'une
règle ne puisse pas échouer à chaque envoi. Un nouveau canal s'ajoute dans `Notifications/Enums/Channel.php`
le jour où l'agent 3 le prend en charge.

**Canal de secours** : pour un incident `CRITICAL`, si le canal prévu échoue, l'agent 3 bascule
sur un canal de secours. C'est une règle technique de l'agent (famille 2, dans son code), pas un
réglage de l'administrateur. L'historique des notifications l'affiche avec le statut `FALLBACK_SENT`.

## Ce que chaque espace voit

```
                Mon compte   Sources   IA
ADMIN           modifier     modifier  choisir le fournisseur + tester le LLM, lire le reste
Membre IT       modifier     lire      lire
Sans rôle       modifier     -         -
```

## Paramètres > IA

**Un seul choix pour l'administrateur : où partent les analyses**, Ollama (chez nous) ou l'API
OpenAI (sur Internet). Tout le reste est en lecture seule.

| Bloc | Ce qui est affiché | D'où ça vient | Qui le change |
|---|---|---|---|
| **Fournisseur du LLM** | `OLLAMA` ou `OPENAI` | Table `ai_settings` (une seule ligne) ; l'agent 2 la lit avant chaque analyse | ✅ **L'administrateur**, avec son mot de passe |
| **LLM** | Modèle utilisé, fournisseurs prêts, état, temps de réponse | Les agents (`GET {AGENTS_API_URL}/status`) ; le test appelle `LLM_BASE_URL` | DevOps, dans le `.env` (famille 1) |
| **Seuils de l'IA** | Seuil de confiance, seuil de similarité, fenêtre de déduplication | Les agents, à chaque affichage | L'équipe IA, par merge request (famille 2) |
| **Politiques verrouillées** | Expiration d'une approbation (30 min, l'action n'est pas exécutée), secrets masqués dans l'audit | Code du backend | L'équipe, par merge request (famille 2) |

- **Le choix du fournisseur est contrôlé**, car choisir OpenAI envoie les logs sur Internet :
  1. administrateur seulement ;
  2. **mot de passe redemandé** : une session volée ne suffit pas ;
  3. liste fermée (`OLLAMA`, `OPENAI`) : aucune adresse saisie, pas de faux LLM possible ;
  4. OpenAI refusé (`409`) si les agents ne l'annoncent pas prêt (`available_providers`, clé
     présente dans leur `.env`) : sinon toutes les analyses échoueraient. Revenir à Ollama est
     toujours possible ;
  5. tracé : `LLM_PROVIDER_CHANGED` (avant, après), `LLM_PROVIDER_CHANGE_FAILED` (raison) ;
  6. **Ollama par défaut et en cas de doute** : si l'agent 2 ne peut pas lire le choix, il
     utilise Ollama, les données ne sortent pas.
- **Rien d'autre n'est modifiable**. Adresse, modèle et clé du LLM : un admin piraté pourrait
  envoyer les logs vers un faux LLM (fuite de données, réponses piégées). Seuils : ce sont des
  choix de l'équipe IA, testés avec ses agents.
- **Aucune copie dans le backend** : il **demande** aux agents à chaque affichage, donc ce qui
  est affiché est ce qui tourne vraiment. Agents injoignables : `OFFLINE`, champs à `null`.
  Réponse hors contrat : `INVALID`, rien n'est affiché.
- **Bouton « Tester la connexion »** (admin) : sans corps, l'adresse vient du `.env`, jamais de
  l'écran (pas de SSRF). 5 tests par minute, chaque test est tracé (`LLM_CONNECTION_TESTED`).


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
| `GET /api/v1/settings/ai` | Tout rôle : fournisseur choisi, modèle, seuils, état des agents, politiques verrouillées | — |
| `PUT /api/v1/settings/ai/llm-provider` | Admin : `OLLAMA` ou `OPENAI`, avec son mot de passe ; OpenAI seulement s'il est prêt dans les agents | `LLM_PROVIDER_CHANGED`, `LLM_PROVIDER_CHANGE_FAILED` |
| `GET /api/v1/internal/settings/llm` | Agent 2 (droit `settings:read`) : le fournisseur choisi, avant chaque analyse | — |
| `POST /api/v1/settings/llm/test` | Admin : le LLM répond-il, en combien de temps ? Sans corps, 5 par minute | `LLM_CONNECTION_TESTED` |
| `GET /api/v1/meta/enums` | Tout utilisateur connecté : listes officielles (rôles, types d'incident, gravités, canaux, types de source, états d'un service, fournisseurs du LLM) | — |

## Règles communes

1. **Une table par sujet** (`sources`, `ai_settings`, `users`), avec des colonnes typées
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

- **Route `GET /status` des agents** (format proposé dans `docs/contrat-echange.md`, section 11) :
  à ajouter par l'équipe IA. D'ici là, Paramètres > IA affiche les agents `OFFLINE`.
  Les seuils affichés sont **toujours ceux des agents** (par exemple 0.7 aujourd'hui, pas le 0.9
  de la maquette) ; un seuil qu'ils n'utilisent pas encore est affiché vide (`null`).

- **Secret de webhook des sources** (l'outil prouve qu'il est bien lui en envoyant une alerte) :
  qui le garde et le vérifie, avec l'équipe IA, puisque l'agent 1 reçoit les webhooks.
