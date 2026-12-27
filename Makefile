# The Wardrobe Lab: common tasks. Run from the repository root.

PYTHON  ?= python3
PY      := backend/.venv/bin/python
VENV    := backend/.venv
NPM     := npm --prefix frontend

.PHONY: setup dev dev-api dev-app test test-api test-app lint gen-api build reproduce reproduce-fixtures remeasure export-methods bench a11y engine engine-parity dev-web build-web web-parity clean

setup: $(VENV)/.installed frontend/node_modules/.installed

$(VENV)/.installed: backend/pyproject.toml
	$(PYTHON) -m venv $(VENV)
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

# Re-run every stored analysis from the originals and compare; fails if anything differs.
# ARGS="--all" checks every stored version; ARGS="--rtol 1e-9" allows a float tolerance.
reproduce:
	cd backend && .venv/bin/python -m wardrobe_lab.cli reproduce $(ARGS)

# The same on a synthetic collection built from scratch (what CI runs; no real photos).
reproduce-fixtures:
	rm -rf .fixtures-data
	cd backend && .venv/bin/python scripts/seed_fixtures.py ../.fixtures-data
	cd backend && .venv/bin/python -m wardrobe_lab.cli --data-dir ../.fixtures-data remeasure
	cd backend && .venv/bin/python -m wardrobe_lab.cli --data-dir ../.fixtures-data reproduce

# Re-run results made by older method versions (old ones are kept) and report every value
# and finding before → after; the report is saved in data/reports/. ARGS="--dry-run" only lists.
remeasure:
	cd backend && .venv/bin/python -m wardrobe_lab.cli remeasure $(ARGS)

# Every method and its parameters, and each storyboard's exact sources, as JSON.
OUT ?= methods.json
export-methods:
	cd backend && .venv/bin/python -m wardrobe_lab.cli export-methods --out ../$(OUT)

# Time the analysis of one photograph at camera size (target: under 10 s).
bench:
	cd backend && .venv/bin/python scripts/bench.py

# Accessibility: axe-core and keyboard checks on every page, on the synthetic collection.
a11y:
	$(NPM) run a11y

# The browser engine: the Python runtime (Pyodide, downloaded once and checked) and the
# engine's code, in frontend/public/engine. Not committed.
engine: setup
	$(NPM) run engine

# The browser engine gives the server's results: synthetic cases measured here, then in
# the engine in Node and in Chromium; fails on any difference (what CI runs).
engine-parity: engine
	rm -rf .engine-parity
	$(PY) backend/scripts/engine_parity.py .engine-parity
	ENGINE_PARITY_DIR=$(CURDIR)/.engine-parity $(NPM) run engine:parity
	cd frontend && ENGINE_PARITY_DIR=$(CURDIR)/.engine-parity node scripts/engine-parity-browser.mjs

# The public web app (ROADMAP, "Public web app"): the four steps and the rules, with the
# local API running in the browser and each visitor's wardrobe in their own browser.
dev-web: engine
	$(NPM) run dev:web

build-web: engine
	$(NPM) run build:web

# The web app answers as the server does (the guided steps, request by request, in Node),
# and works end to end in Chromium, offline, keeping the wardrobe across a reload and
# through a backup (what CI runs).
web-parity: engine
	rm -rf .api-parity
	$(PY) backend/scripts/api_parity.py .api-parity
	API_PARITY_DIR=$(CURDIR)/.api-parity $(NPM) run api:parity
	$(NPM) run build:web
	cd frontend && WEB_E2E_DIR=$(CURDIR)/.api-parity node scripts/web-e2e.mjs

clean:
	rm -rf .engine-parity .api-parity frontend/dist frontend/dist-web backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache .fixtures-data .fixtures-data-a11y
