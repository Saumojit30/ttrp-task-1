"""Tests for src.build_features: exact AC4 schema, 1M/3M/6M features, AC3 leakage, and AC4 rules."""
from datetime import date
import json

import pandas as pd
import pytest

from src.build_features import COLUMNS, build_customer_month
from src.read_export import BadInput


def _write_inputs(tmp_path, orders_rows, customer_ids, events_list, complete_months):
    orders_path = tmp_path / 'orders.parquet'
    pd.DataFrame(
        orders_rows,
        columns=['order_id', 'customer_id', 'order_date', 'latest_status', 'total_units', 'total_value'],
    ).to_parquet(orders_path, index=False)

    customers_path = tmp_path / 'customers.csv'
    pd.DataFrame(
        {'Customer_ID': customer_ids, 'name': ['Shop'] * len(customer_ids), 'city': ['Pune'] * len(customer_ids)}
    ).to_csv(customers_path, index=False)

    events_path = tmp_path / 'order_events.jsonl'
    events_path.write_text('\n'.join(json.dumps(e) for e in events_list) + '\n', encoding='utf-8')

    coverage_path = tmp_path / 'coverage.json'
    coverage_path.write_text(json.dumps({'complete_months': complete_months}), encoding='utf-8')

    return orders_path, customers_path, events_path, coverage_path


def _placed(event_id, order_id, customer_id, ts, lines):
    return {
        'event_id': event_id,
        'order_id': order_id,
        'customer_id': customer_id,
        'ts': ts,
        'status': 'PLACED',
        'lines': lines,
    }


def test_exact_schema_features_and_active_6m_filter(tmp_path):
    orders_rows = [
        ('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 3, 500),
        ('O2', 'C1', date(2025, 2, 15), 'FULFILLED', 2, 300),
        ('O3', 'C1', date(2025, 3, 20), 'FULFILLED', 4, 700),
        ('O4', 'C1', date(2025, 4, 5), 'FULFILLED', 10, 9999),
        ('O5', 'C2', date(2025, 2, 10), 'CANCELLED', 5, 1000),
        ('O6', 'C2', date(2025, 4, 12), 'RETURNED', 2, 400),
    ]
    events = [
        _placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 200}, {'product_id': 'P2', 'qty': 2, 'unit_price_inr': 150}]),
        _placed('E2', 'O2', 'C1', '2025-02-15T05:00:00Z', [{'product_id': 'P2', 'qty': 2, 'unit_price_inr': 150}]),
        _placed('E3', 'O3', 'C1', '2025-03-20T05:00:00Z', [{'product_id': 'P3', 'qty': 4, 'unit_price_inr': 175}]),
        _placed('E4', 'O4', 'C1', '2025-04-05T05:00:00Z', [{'product_id': 'P4', 'qty': 10, 'unit_price_inr': 999}]),
        _placed('E5', 'O5', 'C2', '2025-02-10T05:00:00Z', [{'product_id': 'P1', 'qty': 5, 'unit_price_inr': 200}]),
        _placed('E6', 'O6', 'C2', '2025-04-12T05:00:00Z', [{'product_id': 'P2', 'qty': 2, 'unit_price_inr': 200}]),
    ]
    months = ['2025-01', '2025-02', '2025-03', '2025-04', '2025-05']
    orders_p, cust_p, ev_p, cov_p = _write_inputs(tmp_path, orders_rows, ['C1', 'C2'], events, months)
    out_p = tmp_path / 'processed' / 'customer_month.parquet'

    df = build_customer_month(orders_p, cust_p, ev_p, cov_p, out_p)
    loaded = pd.read_parquet(out_p)
    assert list(loaded.columns) == COLUMNS
    assert df.equals(loaded)

    # C2 had no fulfilled orders in the 6 months before any month, so C2 is excluded.
    assert set(loaded['Customer_ID']) == {'C1'}
    assert set(loaded['buys_next_month']).issubset({0, 1})
    assert not loaded.duplicated(subset=['Customer_ID', 'forecast_month']).any()

    # April for C1: Jan-Mar (orders_1m=1, orders_3m=3, orders_6m=3)
    c1_apr = loaded[(loaded['Customer_ID'] == 'C1') & (loaded['forecast_month'] == '2025-04')].iloc[0]
    assert c1_apr['orders_1m'] == 1
    assert c1_apr['orders_3m'] == 3
    assert c1_apr['orders_6m'] == 3
    assert c1_apr['units_3m'] == 9
    assert c1_apr['value_3m'] == 1500
    assert c1_apr['avg_order_value_3m'] == pytest.approx(500.0)
    assert c1_apr['active_months_6m'] == 3
    assert c1_apr['days_since_last_order'] == (date(2025, 4, 1) - date(2025, 3, 20)).days
    assert c1_apr['distinct_products_3m'] == 3
    assert c1_apr['month_of_year'] == '04'
    assert c1_apr['buys_next_month'] == 1


def test_ac3_changing_only_month_t_events_changes_only_target(tmp_path):
    base_orders = [
        ('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 2, 400),
        ('O2', 'C1', date(2025, 3, 15), 'FULFILLED', 3, 600),
    ]
    base_events = [
        _placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 2, 'unit_price_inr': 200}]),
        _placed('E2', 'O2', 'C1', '2025-03-15T05:00:00Z', [{'product_id': 'P2', 'qty': 3, 'unit_price_inr': 200}]),
    ]
    months = ['2025-01', '2025-02', '2025-03', '2025-04']

    d1 = tmp_path / 'run1'
    d1.mkdir()
    o1, c1, e1, v1 = _write_inputs(d1, base_orders, ['C1'], base_events, months)
    df1 = build_customer_month(o1, c1, e1, v1, d1 / 'cm.parquet')

    # Add a fulfilled order inside month t = 2025-04
    d2 = tmp_path / 'run2'
    d2.mkdir()
    orders2 = base_orders + [('O3', 'C1', date(2025, 4, 8), 'FULFILLED', 5, 1500)]
    events2 = base_events + [
        _placed('E3', 'O3', 'C1', '2025-04-08T05:00:00Z', [{'product_id': 'P9', 'qty': 5, 'unit_price_inr': 300}])
    ]
    o2, c2, e2, v2 = _write_inputs(d2, orders2, ['C1'], events2, months)
    df2 = build_customer_month(o2, c2, e2, v2, d2 / 'cm.parquet')

    r1 = df1[df1['forecast_month'] == '2025-04'].iloc[0]
    r2 = df2[df2['forecast_month'] == '2025-04'].iloc[0]
    feature_cols = [c for c in COLUMNS if c not in ('Customer_ID', 'forecast_month', 'buys_next_month')]
    for col in feature_cols:
        assert r1[col] == r2[col]
    assert r1['buys_next_month'] == 0
    assert r2['buys_next_month'] == 1


def test_ac4_stops_on_missing_month_in_coverage(tmp_path):
    orders_rows = [('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 1, 100)]
    events = [_placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 100}])]
    orders_p, cust_p, ev_p, cov_p = _write_inputs(
        tmp_path, orders_rows, ['C1'], events, ['2025-01', '2025-03']
    )

    with pytest.raises(BadInput, match='missing month 2025-02'):
        build_customer_month(orders_p, cust_p, ev_p, cov_p, tmp_path / 'out.parquet')


def test_ac4_unique_keys_with_duplicate_customer_csv_rows(tmp_path):
    orders_rows = [('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 1, 100)]
    events = [_placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 100}])]
    orders_p, cust_p, ev_p, cov_p = _write_inputs(
        tmp_path,
        orders_rows,
        ['C1', 'C1', 'C2'],
        events,
        ['2025-01', '2025-02', '2025-03'],
    )
    df = build_customer_month(orders_p, cust_p, ev_p, cov_p, tmp_path / 'cm.parquet')
    assert not df.duplicated(subset=['Customer_ID', 'forecast_month']).any()
    assert len(df) == 2  # C1 in 2025-02 and 2025-03
