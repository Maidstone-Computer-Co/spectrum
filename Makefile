.PHONY: test lint package clean

run:
	uv run python -m spectrum.main

test:
	uv run pytest

lint:
	uv run ruff format
	uv run ruff check --fix --unsafe-fixes

package:
	uv run pyinstaller --onefile --windowed spectrum/main.py --name SpectrumEditor

clean:
	rm -rf build dist *.spec __pycache__ .pytest_cache .coverage htmlcov
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
