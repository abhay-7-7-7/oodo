.PHONY: up down logs test lint seed seed-demo seed-season seed-geo openapi smoke geo-demo fairqueue-demo fairqueue-bench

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

seed-geo:
	python -m scripts.seed_geo

openapi:
	python -m scripts.export_openapi

smoke:
	sh scripts/smoke.sh

geo-demo:
	sh scripts/geo_demo.sh

fairqueue-demo:
	python -m scripts.fairqueue_demo

fairqueue-bench:
	python -m scripts.fairqueue_benchmark
