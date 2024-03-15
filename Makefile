.PHONY: help install dev clean test format lint type-check security run docker-build docker-up docker-down migrate

# Colors for terminal output
BLUE := \033[0;34m
NC := \033[0m # No Color

help: ## Show this help message
	@echo '$(BLUE)Available commands:$(NC)'
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(BLUE)%-15s$(NC) %s\n", $$1, $$2}'

install: ## Install dependencies with Poetry
	poetry install

dev: ## Install development dependencies
	poetry install --with dev
	poetry run pre-commit install

clean: ## Clean up Python cache files and build artifacts
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.pyd" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	rm -rf build/
	rm -rf dist/

test: ## Run tests with pytest
	poetry run pytest -v --cov=app --cov-report=html --cov-report=term

test-fast: ## Run tests without coverage
	poetry run pytest -v

format: ## Format code with black and isort
	poetry run black app/ tests/
	poetry run isort app/ tests/

lint: ## Lint code with ruff
	poetry run ruff check app/ tests/

type-check: ## Type check code with mypy
	poetry run mypy app/

security: ## Run security checks with bandit
	poetry run bandit -r app/ -c pyproject.toml

check: format lint type-check ## Run all code quality checks

run: ## Run the application locally
	poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

docker-build: ## Build Docker images
	docker-compose build

docker-up: ## Start Docker containers
	docker-compose up -d

docker-down: ## Stop Docker containers
	docker-compose down

docker-logs: ## Show Docker logs
	docker-compose logs -f

migrate: ## Run database migrations
	poetry run alembic upgrade head

migrate-create: ## Create a new migration (use MESSAGE="description")
	poetry run alembic revision --autogenerate -m "$(MESSAGE)"

migrate-downgrade: ## Downgrade database by 1 migration
	poetry run alembic downgrade -1

db-reset: ## Reset database (drop all tables and run migrations)
	docker-compose down -v
	docker-compose up -d postgres redis
	sleep 5
	poetry run alembic upgrade head

shell: ## Open Python shell with app context
	poetry run python

requirements: ## Export requirements.txt from Poetry
	poetry export -f requirements.txt --output requirements.txt --without-hashes

.DEFAULT_GOAL := help
