# ADR 0005 : Conservation du journal d'audit

- **Statut** : retenu ; règle fixée, archivage à développer avant la première année de données
- **Date** : 1er décembre 2026
- **Auteure** : Fatine Bendiher (Backend / DevSecOps)
- **Code concerné** : `infra/postgres/init/02-audit.sql`, `docs/architecture/audit.md`

## Contexte

Le journal d'audit (`audit.audit_logs`) répond au garde-fou « Tout tracer ». Il est
volontairement **non modifiable** : aucune ligne ne peut être changée ni supprimée, même
par l'administrateur, et chaque ligne est chaînée à la précédente (`audit.verify_chain()`).

Deux problèmes en découlent :

1. **Il ne fait que grandir.** Sans règle, la table grossit pour toujours.
2. **Il contient des données personnelles** :
   - l'email tapé lors d'une connexion échouée ou d'une demande de mot de passe oublié ;
   - les adresses IP ;
   - l'identifiant des utilisateurs.

   Le RGPD impose de ne garder des données personnelles que le temps nécessaire, pour une
   finalité définie.

## Décision

1. **Durée de conservation : 1 an** à partir de la date de la ligne (`occurred_at`).
2. **Finalité** : sécurité de la plateforme. Il s'agit de détecter les attaques (connexions
   échouées répétées, agent qui dépasse ses droits) et de prouver qui a fait quoi en cas
   d'incident. Base légale : intérêt légitime (sécurité du système d'information). Seul
   l'administrateur consulte le journal, en lecture seule, et chaque consultation est
   elle-même tracée.
3. **Au-delà d'un an : archivage, puis retrait de la base**, par une procédure unique,
   elle-même tracée :
   1. **Vérifier** la chaîne (`audit:verify`) : on n'archive pas un journal altéré.
   2. **Exporter** les lignes de plus d'un an dans un fichier, avec l'empreinte SHA-256 du
      fichier.
   3. **Enregistrer une ancre** : le numéro et l'empreinte de la dernière ligne archivée,
      dans une table `audit.archives`, avec la date et l'empreinte du fichier. Sans elle, la
      première ligne restante semblerait avoir perdu sa précédente (« chaînage rompu »).
   4. **Retirer** les lignes archivées. Seule cette procédure en a le droit : elle passe par
      une fonction PostgreSQL dédiée, réservée à l'administrateur de la base, jamais par
      l'application.
   5. **Tracer** l'opération dans le journal (`AUDIT_ARCHIVED` : période, nombre de lignes,
      empreinte du fichier).
4. **Le fichier d'archive** est conservé hors du serveur (sauvegarde chiffrée), pour la
   durée fixée par l'équipe et l'établissement. Il n'est plus consultable par l'application.
5. **`audit.verify_chain()`** sera adaptée pour partir de la dernière ancre au lieu de la
   première ligne.

## Alternatives écartées

- **Tout garder pour toujours** : contraire au RGPD (durée illimitée), et la base grossit
  sans fin.
- **Ne plus enregistrer l'email des connexions échouées** : moins de données personnelles,
  mais on ne voit plus quel compte est attaqué. La durée d'un an répond déjà au problème.
- **Supprimer les vieilles lignes directement** : impossible sans casser la garantie
  « non modifiable », et la chaîne paraîtrait falsifiée.

## Conséquences

- **À développer** avant que la plus vieille ligne de production ait 1 an : la table
  `audit.archives`, la fonction de retrait, la commande d'archivage, l'adaptation de
  `verify_chain()` et leurs tests (`make test-db`). Rien n'est à faire aujourd'hui :
  la production ne contient encore aucune ligne.
- La **politique de confidentialité** de la plateforme doit mentionner le journal
  d'audit : données concernées, finalité, durée d'un an, accès réservé à l'administrateur.
- Le **droit à l'effacement** d'un utilisateur ne s'applique pas au journal avant la fin
  de la durée de conservation : la sécurité du système est une raison légitime de garder
  la trace de ses actions. À indiquer dans la politique de confidentialité.

## À confirmer

- La durée de conservation des **fichiers d'archive**, avec l'établissement (encadrants).
- Qui lance l'archivage : l'administrateur à la main, ou le planificateur
  (`backend-scheduler`), une fois par mois.
