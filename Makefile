.DEFAULT_GOAL := help
COMPOSE ?= docker compose

help: ## Affiche l'aide
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "%-12s %s\n",$$1,$$2}'

init: ## Cree .env depuis .env.example
	@test -f .env || cp .env.example .env

build: ## Construit les images
	$(COMPOSE) build

up: init ## Demarre la stack (dev)
	$(COMPOSE) up -d

up-llm: init ## Demarre la stack avec Ollama
	$(COMPOSE) --profile llm up -d

down: ## Arrete la stack
	$(COMPOSE) down

logs: ## Logs des agents
	$(COMPOSE) logs -f agents-api agents-worker

test: ## Tests unitaires (dans le conteneur)
	$(COMPOSE) run --rm agents-api pytest

lint: ## Ruff + mypy
	$(COMPOSE) run --rm agents-api sh -c "ruff check app tests && mypy app"

scan: ## Scan Trivy de l'image
	trivy image intelliops/agents:latest

prod: ## Demarre en mode production
	$(COMPOSE) -f docker-compose.yml -f docker-compose.prod.yml up -d --build

clean: ## Supprime conteneurs ET volumes
	$(COMPOSE) down -v

.PHONY: help init build up up-llm down logs test lint scan prod clean