# Use project venv — never global Python
VENV := .venv
PY := $(VENV)/Scripts/python
PIP := $(VENV)/Scripts/pip
ifeq ($(OS),Windows_NT)
  PY := $(VENV)/Scripts/python.exe
  PIP := $(VENV)/Scripts/pip.exe
else
  PY := $(VENV)/bin/python
  PIP := $(VENV)/bin/pip
endif

.PHONY: venv install lint typecheck test format run qdrant e2e

venv:
	python -m venv $(VENV)

install: venv
	$(PIP) install -e ".[dev]"

lint:
	$(VENV)/Scripts/ruff check backend 2>/dev/null || $(VENV)/bin/ruff check backend
	$(VENV)/Scripts/ruff format --check backend 2>/dev/null || $(VENV)/bin/ruff format --check backend

typecheck:
	cd backend && ../$(PY) -m mypy app

test:
	cd backend && ../$(PY) -m pytest tests --cov=app --cov-report=term-missing --cov-fail-under=90 -v

format:
	$(VENV)/Scripts/ruff format backend 2>/dev/null || $(VENV)/bin/ruff format backend
	$(VENV)/Scripts/ruff check --fix backend 2>/dev/null || $(VENV)/bin/ruff check --fix backend

run:
	cd backend && ../$(PY) -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

qdrant:
	docker compose up -d qdrant

e2e: qdrant
	cd backend && ../$(PY) -m pytest tests/test_e2e.py -m e2e -v --tb=short
