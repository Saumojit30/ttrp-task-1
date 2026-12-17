# Reflection — `ttrp-task-1` (Data Pipeline & Customer-Month Features)

## 1. What I built

- **`src/read_export.py`**: Reads `data/raw/export/order_events.jsonl` line by line while preserving 1-based line numbers, validates JSON syntax, required fields, ISO-8601 timestamps, allowed statuses (`PLACED`, `FULFILLED`, `CANCELLED`, `RETURNED`), and positive line-item quantities, deduplicates repeated `event_id`s (keeping the first occurrence), and tracks skipped duplicates.
- **`src/build_orders.py`**: Aggregates validated events into `data/processed/orders.parquet` (one row per `order_id`), converting each order's `PLACED` UTC timestamp to Indian Standard Time (`UTC+05:30`), summing `total_units` and `total_value`, and keeping all final statuses (`FULFILLED`, `CANCELLED`, `RETURNED`).
- **`src/build_features.py`**: Builds `data/processed/customer_month.parquet` (one row per `(Customer_ID, forecast_month)` for customers with a fulfilled order in the 6 months before `t`) with features (`orders_1m`, `orders_3m`, `orders_6m`, `units_3m`, `value_3m`, `avg_order_value_3m`, `active_months_6m`, `days_since_last_order`, `distinct_products_3m`, `month_of_year`) and the target `buys_next_month` (`1` if the customer has a `FULFILLED` order in `forecast_month`, else `0`).
- **`src/run_data.py` & `reports/validation_report.json`**: Runs the full pipeline via `make data` and outputs a JSON health report with event counts, duplicate skips, order status counts, row counts, and covered months.
- **`tests/`**: Unit and end-to-end tests covering AC1–AC5.

## 2. How an order's final status was decided

An order can appear in multiple events over time (for example `PLACED` → `FULFILLED` → `RETURNED`). After deduplicating by `event_id` (keeping the first occurrence), `read_export()` groups events by `order_id`, parses each event's `ts` into a UTC `datetime`, sorts each order's events chronologically `(ts, line_no)`, and selects the `status` of the last event in that sorted sequence as `latest_status`.

## 3. Example of possible future-data leakage

When building the row for `(C0001, 2025-04)` to predict `buys_next_month` in April, including an order placed on `2025-04-05` in `orders_3m`, `value_3m`, or `days_since_last_order` would leak future information from April into features meant to represent what was known on `2025-03-31`.

## 4. How I prevented that leakage

In `src/build_features.py`, every feature for a `forecast_month` starting at `m_start` is computed strictly from fulfilled orders with `order_date < m_start`:
- Lookback features filter to `[m_start - 1m, m_start)`, `[m_start - 3m, m_start)`, and `[m_start - 6m, m_start)`.
- `days_since_last_order` filters to `order_date < m_start` and measures `(m_start - last_order_date).days`.
- Only the target `buys_next_month` inspects `[m_start, m_end)`.
- `tests/test_build_features.py` explicitly verifies that an April order sets `buys_next_month = 1` for April without affecting April's features.
