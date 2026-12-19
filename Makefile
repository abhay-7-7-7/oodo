.PHONY: up down logs dev test lint seed seed-demo seed-season showcase demo-facts seed-geo geo-seed reset-demo openapi smoke geo-demo georoute-demo georoute-bench fairqueue-demo fairqueue-bench fieldproof-demo agripulse-demo preflight perf-check e2e

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

dev:
	python -m scripts.dev

lint:
	ruff check app scripts tests
	ruff format --check app scripts tests

test:
	pytest

seed: seed-demo

seed-demo:
	python -m scripts.reset_demo_data --yes --mode demo

showcase:
	python -m scripts.seed_showcase

demo-facts:
	python -m scripts.demo_facts

preflight:
	python -m scripts.preflight

perf-check:
	python -m scripts.perf_check

seed-season:
	python -m scripts.seed --season

seed-geo: geo-seed

geo-seed:
	python -m scripts.seed_geo

reset-demo:
	python -m scripts.reset_demo_data --yes --mode demo

openapi:
	python -m scripts.export_openapi

smoke:
	sh scripts/smoke.sh

geo-demo:
	sh scripts/geo_demo.sh

georoute-demo:
	python -m scripts.georoute_demo

georoute-bench:
	python -m scripts.georoute_benchmark

fairqueue-demo:
	python -m scripts.fairqueue_demo

fairqueue-bench:
	python -m scripts.fairqueue_benchmark

fieldproof-demo:
	python -m scripts.fieldproof_demo

agripulse-demo:
	python -m scripts.agripulse_demo

preflight:
	python -m scripts.preflight

e2e:
	npm --prefix frontend run e2e:real
