.PHONY: dev test lint build clean

dev:
	uvicorn app.main:app --app-dir backend --reload --port 8000

test:
	python tests.py
	pytest backend/tests -v

lint:
	ruff check extractor.py db.py reminders.py app.py notifier.py risk.py line_classifier.py ner_tagger.py backend
	black --check extractor.py db.py reminders.py app.py backend
	mypy backend/app extractor.py db.py reminders.py

build:
	cd web && npm run build

clean:
	rm -rf __pycache__ .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
