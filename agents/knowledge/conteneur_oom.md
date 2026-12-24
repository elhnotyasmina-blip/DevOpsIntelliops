---
id: conteneur_oom
titre: Container killed because it ran out of memory (OOMKilled) and restarting in a loop
version: 2
langue: en
types_incident: [BACKEND, FRONTEND, INFRASTRUCTURE, AI]
sources_evenement: [DOCKER, KUBERNETES]
actions: [get_container_state, get_container_logs, update_memory_limit]
sources:
  - titre: Docker Docs — Resource constraints
    url: https://docs.docker.com/engine/containers/resource_constraints/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Docker Docs — docker container update
    url: https://docs.docker.com/reference/cli/docker/container/update/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Docker Docs — docker container stats
    url: https://docs.docker.com/reference/cli/docker/container/stats/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Docker Docs — docker system events
    url: https://docs.docker.com/reference/cli/docker/system/events/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Docker Docs — Start containers automatically (restart policies)
    url: https://docs.docker.com/engine/containers/start-containers-automatically/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Docker Docs — Compose Deploy Specification
    url: https://docs.docker.com/reference/compose-file/deploy/
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Moby — Docker Engine API (ContainerState, RestartPolicy)
    url: https://github.com/moby/moby/blob/master/api/swagger.yaml
    licence: Apache-2.0
    consulte_le: 2026-12-17
  - titre: Kubernetes Docs — Assign Memory Resources to Containers and Pods
    url: https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/
    licence: CC-BY-4.0
    consulte_le: 2026-12-17
  - titre: Kubernetes Docs — Resource Management for Pods and Containers
    url: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
    licence: CC-BY-4.0
    consulte_le: 2026-12-17
  - titre: Kubernetes Docs — Resize CPU and Memory Resources assigned to Containers
    url: https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/
    licence: CC-BY-4.0
    consulte_le: 2026-12-17
  - titre: Kubernetes Docs — Pod Lifecycle
    url: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
    licence: CC-BY-4.0
    consulte_le: 2026-12-17
---

# Container killed because it ran out of memory (OOMKilled) and restarting in a loop

Adapted from the official Docker and Kubernetes documentation listed in the header.

## Symptoms

- Docker emits an `oom` container event (`docker events`).
- The container state shows OOMKilled: "Whether a process within this container has been killed
  because it ran out of memory since the container was last started."
- The container restarts repeatedly and its restart count grows: RestartCount on Docker ("Number
  of times the container was restarted since it was created, or since daemon was started"),
  Restart Count on Kubernetes.
- Kubernetes: the last state shows `reason: OOMKilled` and `exitCode: 137`; pod events show
  "Back-off restarting failed container"; node events can show "Memory cgroup out of memory:
  Kill process …". The pod may show `CrashLoopBackOff`: the kubelet "restarts them with an
  exponential backoff delay (10s, 20s, 40s, …), that is capped at 300 seconds (5 minutes)", reset
  once the container "has executed for 10 minutes without any problems".
- Docker: with a restart policy, "An ever increasing delay (double the previous delay, starting
  at 100ms) is added before each restart to prevent flooding the server."

## Checks

- Action get_container_state: read OOMKilled, the last exit code, the restart count and the
  memory limit. The proof is the OOMKilled flag, not the exit code alone (IntelliOps rule).
- Action get_container_logs: read the last logs before the kill, to see what the application
  was doing. Kubernetes: "Use `kubectl logs <name-of-pod>` to check the logs of the container.
  This is often the most direct way to diagnose the issue causing the crashes."
- Docker, manually: `docker inspect <container>` (State.OOMKilled, State.ExitCode, RestartCount,
  HostConfig.Memory, "Memory limit in bytes"); `docker stats` column `MEM USAGE / LIMIT`: "the
  total memory the container is using, and the total amount of memory it is allowed to use".
- Kubernetes, manually: "To check whether a container is being killed because it is hitting a
  resource limit, call `kubectl describe pod` on the Pod of interest" (Last State, Reason, Exit
  Code, Restart Count); `kubectl describe nodes` for the kill record.
- Kubernetes: do not confuse with eviction: "If a container exceeds its memory request and the
  node that it runs on becomes short of memory overall, it is likely that the Pod the container
  belongs to will be evicted."
- Compare: does memory grow without stopping until the limit (possible leak), or does the
  application need more memory than its limit for its normal work? (IntelliOps rule)

## Causes and triggers

- Kubernetes: "If a Container allocates more memory than its limit, the Container becomes a
  candidate for termination." The kernel "typically, intervenes by stopping one of the processes
  in the container that tried to allocate memory. If that process is the container's PID 1, and
  the container is marked as restartable, Kubernetes restarts the container."
- Kubernetes: "terminations only happen when the kernel detects memory pressure. Thus, a
  container that over allocates memory may not be immediately killed."
- Docker: `-m` or `--memory` is "The maximum amount of memory the container can use." Without a
  limit, when the host runs short the kernel "starts killing processes to free up memory. Any
  process is subject to killing, including Docker and other important applications."
- Cause 1: the memory limit is too low for the real needs of the application.
- Cause 2: a memory leak in the application code.
- Cause 3 (Kubernetes): files in a memory-backed `emptyDir`: "The kubelet tracks `tmpfs` emptyDir
  volumes as container memory use", and this memory "can not be reclaimed when the system or the
  pod are under memory pressure."
- The trigger is what made memory grow just before the kill (for example a request or a job
  heavier than usual). Look for it in the logs and cite it in the analysis (IntelliOps rule).

## Remediations

- Kubernetes: "Your next step might be to check the application code for a memory leak. If you
  find that the application is behaving how you expect, consider setting a higher memory limit
  (and possibly request) for that container."
- Memory leak: fix the application code (manual fix by the developers, not in the catalogue).
- Limit too low: raise the limit with action update_memory_limit (human approval required).
  First "Perform tests to understand the memory requirements of your application before placing
  it into production" (Docker).
- Docker: "The `docker update` command dynamically updates container configuration" (`-m`,
  `--memory`), "not supported for Windows containers". Compose: `deploy.resources.limits.memory`
  ("The platform must prevent the container to allocate more").
- Kubernetes, two ways: "The cloud native approach to changing a Pod's resources is to update the
  Pod template in the workload object (such as a Deployment or StatefulSet)"; or in-place resize
  (stable since Kubernetes 1.35) with `kubectl patch pod <pod-name> --subresource resize`. A
  `RestartContainer` resize policy "is often necessary for memory changes because many
  applications and runtimes cannot adjust their memory allocation dynamically."
- Docker: "Ensure that your application runs only on hosts with adequate resources."

## Never do

- Docker: "You shouldn't try to circumvent these safeguards by manually setting `--oom-score-adj`
  to an extreme negative number on the daemon or a container, or by setting `--oom-kill-disable`
  on a container." "If the `-m` flag isn't set, the host can run out of memory and the kernel may
  need to kill the host system's processes to free memory."
- Do not conclude out-of-memory from exit code 137 alone: check the OOMKilled flag (IntelliOps
  rule).
- Do not only restart the container: it is already restarted automatically, and it will be
  killed again while its memory need exceeds its limit (IntelliOps rule).
- Do not raise the limit to hide a memory leak: memory will also reach the new limit
  (IntelliOps rule).
