# Wholesale Order Repeat-Purchase Data Pipeline

This project converts raw wholesale order event logs (`data/raw/export/order_events.jsonl`) into clean, analysis-ready Parquet datasets and a pipeline validation report.

## What the pipeline builds

1. **`src/read_export.py`** — Reads `order_events.jsonl` line by line, validates JSON syntax, required fields, timestamps, allowed statuses (`PLACED`, `FULFILLED`, `CANCELLED`, `RETURNED`), and positive `PLACED` line quantities, deduplicates repeated `event_id`s (keeping the first occurrence), and determines each order's latest status.
2. **`src/build_orders.py`** — Aggregates events into one row per order in `data/processed/orders.parquet`, converting `PLACED` UTC timestamps to IST (`UTC+05:30`), summing `total_units` and `total_value`, and retaining all final statuses (`FULFILLED`, `CANCELLED`, `RETURNED`).
3. **`src/build_features.py`** — Builds one row per `(Customer_ID, forecast_month)` in `data/processed/customer_month.parquet` for customers with at least one fulfilled order in the prior 6 months, with features (`orders_1m`, `orders_3m`, `orders_6m`, `units_3m`, `value_3m`, `avg_order_value_3m`, `active_months_6m`, `days_since_last_order`, `distinct_products_3m`, `month_of_year`) and target (`buys_next_month`).
4. **`src/run_data.py`** — Runs the full pipeline end-to-end and writes `reports/validation_report.json`.
5. **`src/describe.py`** — Reconciles monthly dataset totals with raw CSVs, computes monthly new vs. returning order-value median/IQR, estimates a 95% customer-cluster bootstrap CI, and writes `reports/describe.json` and `reports/describe.md`.

## Setup

```bash
make setup
make doctor
```

(On Windows, run from Git Bash or use `.venv\Scripts\python.exe` directly.)

## How to run `make data`

```bash
make data
```

Without `make`, run:

```bash
python -m src.run_data
```

This generates:
- `data/processed/orders.parquet`
- `data/processed/customer_month.parquet`
- `reports/validation_report.json`

## How to run `make describe`

```bash
make describe
```

Without `make`, run:

```bash
python -m src.describe
```

This generates:
- `reports/describe.json`
- `reports/describe.md`

## How to run `make test`

```bash
make test
```

Without `make`, run:

```bash
python .ttrp/run_tests.py
```

Or run `pytest` directly:

```bash
python -m pytest -v
```
