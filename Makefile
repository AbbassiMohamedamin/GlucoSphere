# GlucoSphere
#
# Quick start:
#   cp .env.example .env
#   make up        # build and start postgres, neo4j, api, web
#   make seed      # question bank, knowledge graph, demo patients
#
# The ML targets run on the host (they need data/ and write models/), not in
# the container.

SHELL := /bin/sh
COMPOSE := docker compose
PY := python
PYPATH := backend:ml

.DEFAULT_GOAL := help
.PHONY: help up down clean logs ps restart build seed reproject migration \
        migrate train explain eval-dr dataset test lint api web

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
	  awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# --- stack -----------------------------------------------------------------

up: ## Build and start the whole stack
	$(COMPOSE) up -d --build
	@echo ""
	@echo "  API    http://localhost:8000/docs"
	@echo "  Web    http://localhost:5173"
	@echo "  Neo4j  http://localhost:7474"

down: ## Stop the stack (keeps volumes)
	$(COMPOSE) down

clean: ## Stop the stack AND delete all data volumes
	$(COMPOSE) down -v

logs: ## Tail all logs
	$(COMPOSE) logs -f

ps: ## Show container status
	$(COMPOSE) ps

restart: ## Restart the API only
	$(COMPOSE) restart api

build: ## Rebuild images without starting
	$(COMPOSE) build

# --- data ------------------------------------------------------------------

seed: ## Seed questions, knowledge graph, demo patients and content
	$(COMPOSE) exec api python -m app.seed

reproject: ## Rebuild the Neo4j projection from Postgres
	$(COMPOSE) exec api python -m app.reproject

migrate: ## Apply database migrations
	$(COMPOSE) exec api alembic upgrade head

migration: ## Create a migration: make migration m="add x"
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(m)"

# --- machine learning (runs on the host) ------------------------------------

train: ## Train the lab-free lifestyle model and refresh SHAP values
	PYTHONPATH=$(PYPATH) $(PY) ml/train_lifestyle.py --tier lifestyle
	PYTHONPATH=$(PYPATH) $(PY) ml/explain.py --tier lifestyle

explain: ## Recompute SHAP information values for both tiers
	PYTHONPATH=$(PYPATH) $(PY) ml/explain.py --tier lifestyle
	PYTHONPATH=$(PYPATH) $(PY) ml/explain.py --tier clinical

eval-dr: ## Re-derive the retinopathy preprocessing and its real metrics
	PYTHONPATH=$(PYPATH) $(PY) ml/eval_retinopathy.py --limit 300 --out models/retinopathy/eval.json

dataset: ## Print dataset summaries for both tiers
	PYTHONPATH=$(PYPATH) $(PY) ml/build_dataset.py --tier lifestyle
	PYTHONPATH=$(PYPATH) $(PY) ml/build_dataset.py --tier clinical

# --- development ------------------------------------------------------------

api: ## Run the API on the host (needs postgres + neo4j up)
	PYTHONPATH=$(PYPATH) $(PY) -m uvicorn app.main:app --reload --port 8000

web: ## Run the Vite dev server
	cd frontend && npm run dev

test: ## Run the backend test suite
	PYTHONPATH=$(PYPATH) $(PY) -m pytest backend/tests -q

lint: ## Lint the Python code
	ruff check backend ml
