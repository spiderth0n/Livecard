.PHONY: help install test lint run demo
VENV ?= .venv
PY := $(VENV)/bin/python

help: ## Show targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

install: ## Create venv and install in editable mode with dev extras
	python3 -m venv $(VENV)
	$(PY) -m pip install -q -e ".[dev]"

test: ## Run tests (offline) and lint
	$(PY) -m pytest
	$(PY) -m ruff check .

lint: ## Ruff check
	$(PY) -m ruff check .

run: ## Start the PWA preview/editor on http://127.0.0.1:8765
	cd examples/profile && ../../$(VENV)/bin/livecard preview

demo: ## Offline demo: render the example profile from cached sample data into demo-out/
	rm -rf demo-out && mkdir -p demo-out/.livecard
	cp examples/profile/README.tpl.md examples/profile/livecard.json demo-out/
	cp examples/profile/sample-data.json demo-out/.livecard/data.json
	cd demo-out && ../$(VENV)/bin/livecard render --offline
	@echo "--- demo-out/README.md ---" && cat demo-out/README.md
	@ls demo-out/cards
