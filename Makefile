# The Wardrobe Lab: common tasks. Run from the repository root.

PY      := backend/.venv/bin/python
VENV    := backend/.venv
NPM     := npm --prefix frontend

.PHONY: setup dev dev-api dev-app test test-api test-app lint gen-api build reproduce clean

setup: $(VENV)/.installed frontend/node_modules/.installed

$(VENV)/.installed: backend/pyproject.toml
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q -e 'backend[dev]'
	touch $@

frontend/node_modules/.installed: frontend/package-lock.json
	$(NPM) ci
	touch $@

dev: setup
	@echo "API  http://127.0.0.1:8000/api/health"
	@echo "App  http://localhost:5173  (style sheet: /style)"
	$(MAKE) -j2 dev-api dev-app

dev-api:
	cd backend && .venv/bin/python -m wardrobe_lab.main

dev-app:
	$(NPM) run dev

test: test-api test-app

test-api:
	cd backend && .venv/bin/pytest

test-app:
	$(NPM) test

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy wardrobe_lab
	$(NPM) run lint

# Regenerate the TypeScript API types from the FastAPI schema.
gen-api:
	cd backend && .venv/bin/python scripts/export_openapi.py
	$(NPM) run gen:api

build:
	$(NPM) run build

reproduce:
	@echo "Nothing to reproduce yet: the first analyzer arrives in M4 (see ROADMAP.md)."

clean:
	rm -rf frontend/dist backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache
