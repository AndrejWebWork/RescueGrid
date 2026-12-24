.PHONY: test benchmark seed-demo demo migrate

PYTHON ?= python3

test:
	cd backend && $(PYTHON) -m pytest -q

benchmark:
	$(PYTHON) scripts/export_artifacts.py

evidence:
	$(PYTHON) experiments/run_study.py experiments/configs/toy_paired.json
	@echo "Evidence includes evacuation rows and the medical block M01 M02 M03."

seed-demo:
	cd backend && $(PYTHON) -c "from app.store import STORE; print(len(STORE.networks), 'networks', len(STORE.scenarios), 'scenarios')"

migrate:
	cd backend && alembic upgrade head

demo:
	./scripts/dev.sh
