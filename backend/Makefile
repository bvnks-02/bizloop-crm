.PHONY: help dev test prod-up prod-down prod-logs voice-models voice-up migrate shell backup

COMPOSE_PROD = docker compose -f docker-compose.prod.yml

help: ## Show commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

dev: ## Run the API locally with live reload (Docker)
	docker compose up --build

test: ## Run the backend test suite
	.venv/bin/python manage.py test tests --parallel 1

prod-up: ## Build and start the production stack (refuses when checks are red)
	../scripts/require-green.sh
	$(COMPOSE_PROD) up -d --build

prod-down: ## Stop the production stack
	$(COMPOSE_PROD) down

prod-logs: ## Follow production logs
	$(COMPOSE_PROD) logs -f --tail 100

voice-models: ## Download the local voice models (~1.3 GB)
	./scripts/download-voice-models.sh

voice-up: ## Start the stack including local voice models (refuses when checks are red)
	../scripts/require-green.sh
	$(COMPOSE_PROD) --profile voice up -d --build

migrate: ## Run migrations in production
	$(COMPOSE_PROD) exec api python manage.py migrate

shell: ## Django shell in production
	$(COMPOSE_PROD) exec api python manage.py shell

backup: ## Dump the database to backups/
	mkdir -p backups && $(COMPOSE_PROD) exec -T db sh -c 'pg_dump -U $$POSTGRES_USER $$POSTGRES_DB' | gzip > backups/bizloop-$$(date +%F-%H%M).sql.gz
