.PHONY: dev test assets docker-build

dev:
	.venv/bin/python -m backend.app.server

test:
	.venv/bin/python -m unittest discover -s tests

assets:
	MPLCONFIGDIR=/private/tmp .venv/bin/python scripts/prepare_demo_assets.py

docker-build:
	docker build -t route-resilience .
