# Makefile for Document Assistant Project
# Simplifies common development tasks

.PHONY: help install install-dev setup test lint format clean docker-up docker-down tf-init tf-plan tf-apply migrate run

# Default target
help:
	@echo "Document Assistant - Available Commands:"
	@echo ""
	@echo "Setup & Installation:"
	@echo "  make install       - Install production dependencies"
	@echo "  make install-dev   - Install development dependencies"
	@echo "  make setup         - Complete project setup (install + env + db)"
	@echo ""
	@echo "Development:"
	@echo "  make run           - Start the FastAPI application"
	@echo "  make docker-up     - Start local PostgreSQL with Docker"
	@echo "  make docker-down   - Stop Docker services"
	@echo ""
	@echo "Database:"
	@echo "  make migrate       - Run database migrations"
	@echo "  make migrate-create NAME=description - Create new migration"
	@echo ""
	@echo "Testing & Quality:"
	@echo "  make test          - Run all tests"
	@echo "  make test-cov      - Run tests with coverage report"
	@echo "  make lint          - Run linters (flake8, mypy)"
	@echo "  make format        - Format code (black, isort)"
	@echo ""
	@echo "Terraform (Infrastructure):"
	@echo "  make tf-init       - Initialize Terraform"
	@echo "  make tf-plan       - Preview infrastructure changes"
	@echo "  make tf-apply      - Create/update Azure resources"
	@echo "  make tf-destroy    - Destroy all Azure resources"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean         - Remove generated files"
	@echo "  make docs          - Generate documentation"

# Installation
install:
	pip install -r requirements.txt

install-dev:
	pip install -r requirements-dev.txt
	pre-commit install

setup: install-dev
	@echo "Setting up project..."
	@if [ ! -f .env ]; then cp .env.example .env; echo "Created .env file - please edit with your values"; fi
	@echo "Setup complete! Next steps:"
	@echo "  1. Edit .env with your Azure credentials"
	@echo "  2. Run 'make tf-apply' to create Azure resources"
	@echo "  3. Run 'make migrate' to set up database"
	@echo "  4. Run 'make run' to start the application"

# Development
run:
	uvicorn src.services.main:app --reload --host 0.0.0.0 --port 8000

docker-up:
	docker-compose up -d postgres
	@echo "Waiting for PostgreSQL to be ready..."
	@sleep 5
	@echo "PostgreSQL is ready!"

docker-down:
	docker-compose down

# Database
migrate:
	alembic upgrade head

migrate-create:
	@if [ -z "$(NAME)" ]; then echo "Usage: make migrate-create NAME=description"; exit 1; fi
	alembic revision --autogenerate -m "$(NAME)"

migrate-downgrade:
	alembic downgrade -1

# Testing
test:
	pytest tests/ -v

test-cov:
	pytest tests/ --cov=src --cov-report=html --cov-report=term

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v

# Code Quality
lint:
	flake8 src/ tests/
	mypy src/
	pylint src/

format:
	black src/ tests/
	isort src/ tests/

# Terraform
tf-init:
	cd infrastructure/terraform && terraform init

tf-plan:
	cd infrastructure/terraform && terraform plan

tf-apply:
	cd infrastructure/terraform && terraform apply

tf-destroy:
	cd infrastructure/terraform && terraform destroy

tf-output:
	cd infrastructure/terraform && terraform output

tf-fmt:
	cd infrastructure/terraform && terraform fmt -recursive

# Documentation
docs:
	mkdocs build
	@echo "Documentation built in site/"

docs-serve:
	mkdocs serve

# Cleaning
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	rm -rf htmlcov/
	rm -rf .coverage
	rm -rf dist/
	rm -rf build/

# Ingestion Scripts (once implemented)
ingest-azure:
	python scripts/ingest_initial_data.py --source azure

ingest-aws:
	python scripts/ingest_initial_data.py --source aws

ingest-gcp:
	python scripts/ingest_initial_data.py --source gcp

# Evaluation (once implemented)
evaluate:
	python scripts/run_evaluation.py

# Pricing Report
pricing:
	python scripts/generate_pricing_report.py
