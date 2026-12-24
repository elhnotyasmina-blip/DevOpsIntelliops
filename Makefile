.DEFAULT_GOAL := help
COMPOSE ?= docker compose
# Production : profil edge = portier HTTPS (traefik), seule entree publique
PROD    := $(COMPOSE) -f docker-compose.yml -f docker-compose.prod.yml --profile edge
COMPONENTS := backend frontend agents

help: ## Affiche l'aide
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "%-16s %s\n",$$1,$$2}'

# ------------------------------------------------------------------ installation
init: ## Cree .env depuis .env.example
	@test -f .env || cp .env.example .env

key: ## Genere une APP_KEY Laravel (a coller dans BACKEND_APP_KEY du .env)
	@docker run --rm alpine:3.22 sh -c 'echo "base64:$$(head -c 32 /dev/urandom | base64)"'

agent-secret: ## Genere un secret fort (AGENT_*_SECRET, ORCHESTRATOR_SECRET, PROMETHEUS_CLIENT_SECRET, KEYCLOAK_*_PASSWORD, QDRANT_API_KEY du .env de prod)
	@docker run --rm alpine:3.22 sh -c 'head -c 32 /dev/urandom | od -An -tx1 | tr -d " \n"; echo'

webhook-secret: ## Genere le secret d'une source (a mettre dans secrets/webhooks/<source>, voir secrets/README.md)
	@docker run --rm alpine:3.22 sh -c 'echo "whsec_$$(head -c 32 /dev/urandom | base64)"'

# ------------------------------------------------------------------ developpement
build: ## Construit les images (dev)
	$(COMPOSE) build

up: init ## Demarre la stack (dev)
	$(COMPOSE) up -d

up-llm: init ## Demarre la stack avec Ollama
	$(COMPOSE) --profile llm up -d

up-monitoring: init ## Demarre la stack avec le monitoring (Prometheus, Grafana, Alertmanager, exporters)
	$(COMPOSE) --profile monitoring up -d

webhooks-dev-secrets: ## Cree les secrets de dev manquants des 9 sources (secrets/webhooks/)
	@sh scripts/dev-webhook-secrets.sh

webhooks-check: ## Envoie un message de test a chaque source et verifie la reponse (dev)
	@$(COMPOSE) --profile webhooks-check run --rm webhook-check

webhooks: init webhooks-dev-secrets ## Ouvre l'entree des webhooks des 9 sources en local (http://127.0.0.1:8090/ingest/<source>)
	$(COMPOSE) --profile webhooks up -d webhook-gateway

webhooks-stop: ## Ferme l'entree des webhooks (dev)
	$(COMPOSE) --profile webhooks stop webhook-gateway

down: ## Arrete la stack
	$(COMPOSE) down

ps: ## Etat des services
	$(COMPOSE) ps

logs: ## Logs (tous, ou un service : make logs s=backend)
	$(COMPOSE) logs -f $(s)

# ------------------------------------------------------------------ base de donnees
db-init: ## (Re)joue l'initialisation PostgreSQL (roles, schemas, audit) sur un volume existant
	$(COMPOSE) exec postgres sh /docker-entrypoint-initdb.d/01-roles-schemas.sh
	$(COMPOSE) exec postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -f /docker-entrypoint-initdb.d/02-audit.sql'
	$(COMPOSE) exec postgres sh /docker-entrypoint-initdb.d/03-monitoring.sh

migrate: ## Migrations Laravel (dev)
	$(COMPOSE) exec backend php artisan migrate

audit-verify: ## Verifie que personne n'a modifie ni supprime de ligne du journal d'audit
	$(COMPOSE) exec backend php artisan audit:verify

# ------------------------------------------------------------------ backend
backend-shell: ## Shell dans le conteneur backend
	$(COMPOSE) exec backend bash

backend-install: ## composer install (apres modification de composer.lock)
	$(COMPOSE) exec backend composer install

# ------------------------------------------------------------------ agents
agents-lock: ## Regenere requirements.lock / requirements-dev.lock (apres modif des .txt)
	docker run --rm -v "$(CURDIR)/agents:/src" -w /src python:3.12.16-slim-trixie sh -c '\
	  pip install -q uv==0.13.7 && \
	  uv pip compile requirements.txt --universal --python-version 3.12 --generate-hashes -o requirements.lock && \
	  uv pip compile requirements-dev.txt --universal --python-version 3.12 --generate-hashes -c requirements.lock -o requirements-dev.lock'

# ------------------------------------------------------------------ qualite
test: $(addprefix test-,$(COMPONENTS)) test-db test-monitoring test-webhooks test-edge ## Chaine qualite des 3 composants (cible Docker "test") + base + monitoring + webhooks + portier HTTPS

test-db: ## Tests de la base (journal d'audit) sur un PostgreSQL jetable
	sh scripts/test-db.sh

test-monitoring: ## Regles d'alerte, configuration Prometheus / Alertmanager, tableaux de bord
	sh scripts/test-monitoring.sh

test-edge: ## Portier HTTPS (Traefik reel) : redirection, HSTS, TLS, vraie adresse, staging reserve
	sh scripts/test-edge.sh

test-zap: ## DAST : OWASP ZAP (baseline) sur le vrai frontend derriere le portier HTTPS
	sh scripts/test-zap.sh

test-sauvegarde: ## Sauvegardes PostgreSQL (pgBackRest reel) : restauration, derniere minute, sinistre, sabotages
	sh scripts/test-sauvegarde.sh

test-webhooks: ## Entree des webhooks (nginx + agent 1 reels) : adresses, signature, limites
	docker build --target test -t intelliops/agents:test agents
	sh scripts/test-webhooks.sh intelliops/agents:test

test-backend: ## Pint + PHPStan + Deptrac + PHPUnit
	docker build --target test -t intelliops/backend:test backend
	sh scripts/test-backend.sh intelliops/backend:test

test-frontend: ## ESLint + Prettier + tsc + Vitest
	docker build --target test -t intelliops/frontend:test frontend
	docker run --rm intelliops/frontend:test

test-agents: ## Ruff + mypy + pytest
	docker build --target test -t intelliops/agents:test agents
	docker run --rm intelliops/agents:test

scan: ## Scan Trivy des images de production
	@for c in $(COMPONENTS); do trivy image --severity HIGH,CRITICAL intelliops/$$c:latest; done

# ------------------------------------------------------------------ production
prod: ## Demarre en mode production
	$(PROD) up -d --build

prod-migrate: ## Migrations Laravel (production)
	$(PROD) exec backend php artisan migrate --force

prod-webhooks: ## Ouvre l'entree des webhooks (apres HTTPS et secrets : docs/architecture/sources.md)
	$(PROD) --profile webhooks up -d webhook-gateway

prod-webhooks-stop: ## Ferme l'entree des webhooks (production)
	$(PROD) --profile webhooks stop webhook-gateway

prod-down: ## Arrete la production
	$(PROD) down

clean: ## Supprime conteneurs ET volumes (donnees perdues)
	$(COMPOSE) down -v

.PHONY: help init key build up up-llm down ps logs db-init migrate audit-verify backend-shell backend-install \
	agents-lock webhook-secret webhooks webhooks-dev-secrets webhooks-check webhooks-stop test-webhooks test-edge test-zap test-sauvegarde prod-webhooks prod-webhooks-stop test test-backend test-frontend test-agents test-db test-monitoring scan prod prod-migrate prod-down clean
