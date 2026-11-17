# IntelliOps
Plateforme de supervision, d'analyse et de gestion des incidents (ENSA Tanger - GINF2).

## Demarrage rapide
```bash
make init        # cree .env
make up          # postgres, qdrant, agents, prometheus, grafana, mailpit
make up-llm      # + Ollama (bonus)
```
| Service | URL |
|---|---|
| Agents API | http://localhost:8000/health |
| Qdrant | http://localhost:6333/dashboard |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Mailpit | http://localhost:8025 |

Backend (Laravel) et frontend (React) : geres par d'autres membres, a rattacher au reseau `intelliops-net`.
