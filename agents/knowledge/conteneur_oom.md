---
id: conteneur_oom
titre: Conteneur tué par manque de mémoire (OOMKilled) et redémarrages en boucle
version: 1
langue: fr
types_incident: [BACKEND, FRONTEND, INFRASTRUCTURE, AI]
sources_evenement: [DOCKER, KUBERNETES]
actions: [get_container_state, get_container_logs, update_memory_limit]
sources:
  - titre: Docker Docs — Resource constraints
    url: https://docs.docker.com/engine/containers/resource_constraints/
    licence: Apache-2.0
    consulte_le: 2026-12-16
  - titre: Docker Docs — docker container update
    url: https://docs.docker.com/reference/cli/docker/container/update/
    licence: Apache-2.0
    consulte_le: 2026-12-16
  - titre: Docker Docs — Start containers automatically (restart policies)
    url: https://docs.docker.com/engine/containers/start-containers-automatically/
    licence: Apache-2.0
    consulte_le: 2026-12-16
  - titre: Docker Docs — Compose Deploy Specification
    url: https://docs.docker.com/reference/compose-file/deploy/
    licence: Apache-2.0
    consulte_le: 2026-12-16
  - titre: Moby — Docker Engine API (ContainerState)
    url: https://github.com/moby/moby/blob/master/api/swagger.yaml
    licence: Apache-2.0
    consulte_le: 2026-12-16
  - titre: Kubernetes Docs — Assign Memory Resources to Containers and Pods
    url: https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/
    licence: CC-BY-4.0
    consulte_le: 2026-12-16
  - titre: Kubernetes Docs — Resource Management for Pods and Containers
    url: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
    licence: CC-BY-4.0
    consulte_le: 2026-12-16
  - titre: Kubernetes Docs — Pod Lifecycle
    url: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
    licence: CC-BY-4.0
    consulte_le: 2026-12-16
---

# Conteneur tué par manque de mémoire (OOMKilled) et redémarrages en boucle

## Symptômes

- Le conteneur s'arrête puis redémarre en boucle : son nombre de redémarrages augmente
  (RestartCount côté Docker, Restart Count côté Kubernetes).
- L'état du conteneur indique OOMKilled : un processus du conteneur a été tué parce qu'il
  manquait de mémoire, depuis le dernier démarrage du conteneur.
- Kubernetes : le dernier état du conteneur montre la raison OOMKilled et le code de sortie 137.
  Le pod peut passer en CrashLoopBackOff : le kubelet redémarre le conteneur avec un délai
  croissant (10 s, 20 s, 40 s…, plafonné à 300 s, remis à zéro après 10 minutes sans incident).
- Docker : avec une politique de redémarrage (on-failure, always, unless-stopped), le moteur
  redémarre le conteneur en doublant le délai à chaque fois, à partir de 100 ms.

## Vérifications

- Action get_container_state : lire l'indicateur OOMKilled, le dernier code de sortie, le nombre
  de redémarrages et la limite mémoire configurée. La preuve du manque de mémoire est
  l'indicateur OOMKilled, pas le code de sortie seul.
- Action get_container_logs : lire les derniers logs avant l'arrêt pour savoir ce que faisait
  l'application (requête, traitement, volume de données) au moment où la mémoire a manqué.
- Docker, à la main : docker inspect sur le conteneur (State.OOMKilled, State.ExitCode,
  RestartCount, HostConfig.Memory).
- Kubernetes, à la main : kubectl describe pod sur le pod (Last State, Reason, Exit Code,
  Restart Count) ou kubectl get pod avec --output=yaml.
- Comparer : la consommation monte-t-elle sans arrêt jusqu'à la limite (fuite possible), ou
  l'application a-t-elle simplement besoin de plus de mémoire que sa limite pour son travail
  normal ?

## Causes et déclencheurs

- Le conteneur a voulu utiliser plus de mémoire que sa limite (option -m ou --memory de Docker,
  resources.limits.memory de Kubernetes). La limite est appliquée par le noyau Linux : il tue le
  processus (OOM kill), puis le conteneur est redémarré s'il peut l'être.
- Sans limite sur le conteneur, c'est la mémoire de l'hôte qui s'épuise : le noyau commence alors
  à tuer des processus pour libérer de la mémoire.
- Cause 1 : la limite est trop basse pour le besoin réel de l'application.
- Cause 2 : une fuite mémoire dans le code de l'application ; la consommation monte jusqu'à
  n'importe quelle limite.
- Le déclencheur est ce qui a fait monter la mémoire juste avant l'arrêt (par exemple une
  requête ou un traitement plus lourd que d'habitude) : il se cherche dans les logs et doit être
  cité dans l'analyse.

## Remédiations

- Fuite mémoire : corriger le code de l'application. C'est une correction manuelle de l'équipe
  de développement, hors catalogue.
- Limite trop basse (application normale, besoin réel supérieur) : augmenter la limite mémoire,
  et si besoin la mémoire demandée (requests) sous Kubernetes. Action update_memory_limit, avec
  validation humaine. Avant de choisir la nouvelle valeur, mesurer le besoin mémoire réel de
  l'application par des tests.
- Docker : docker container update -m modifie la limite d'un conteneur en cours d'exécution
  (non disponible pour les conteneurs Windows). Avec Docker Compose, la limite se déclare dans
  deploy.resources.limits.memory.
- Kubernetes : la limite se déclare dans la définition du conteneur, resources.limits.memory
  (et resources.requests.memory).

## À ne jamais faire

- Ne jamais désactiver la protection du noyau : pas de --oom-kill-disable et pas de
  --oom-score-adj à une valeur très négative. La documentation Docker interdit explicitement de
  contourner ces protections.
- Ne jamais conclure au manque de mémoire sur le seul code de sortie 137 : vérifier l'indicateur
  OOMKilled.
- Ne pas se contenter de redémarrer le conteneur : il est déjà redémarré automatiquement, et il
  sera tué de nouveau tant que son besoin dépasse sa limite.
- Ne pas augmenter la limite pour masquer une fuite mémoire : la consommation atteindra aussi la
  nouvelle limite.
