# Data Science & ML starter. On Windows, run these from Git Bash (see README), or use the python commands shown.
# Add your own targets below (for example: describe, split, baseline, train, test-once).
PY ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || ([ -x .venv/Scripts/python.exe ] && echo .venv/Scripts/python.exe) || echo python3)

.PHONY: setup doctor data describe test

setup:            ## make a virtual environment and install the libraries
	python3 -m venv .venv || python -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

doctor:           ## check your laptop is ready, with the fix for anything missing
	$(PY) tools/doctor.py

data:             ## build orders.parquet, customer_month.parquet, and validation_report.json
	$(PY) -m src.run_data

describe:         ## reconcile processed data with raw data and write describe reports
	$(PY) -m src.describe

test:             ## run every test, the same way GitHub Actions does
	$(PY) .ttrp/run_tests.py
