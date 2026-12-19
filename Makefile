.PHONY: up down logs test lint seed seed-demo seed-season openapi smoke

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

lint:
	ruff check app scripts tests
	ruff format --check app scripts tests

test:
	pytest

seed: seed-demo

seed-demo:
	python -m scripts.seed --demo

seed-season:
	python -m scripts.seed --season

openapi:
	python -m scripts.export_openapi

smoke:
	sh scripts/smoke.sh
