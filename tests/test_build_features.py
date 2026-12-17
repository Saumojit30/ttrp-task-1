"""Tests for src.build_features: 3M features, FULFILLED-only rule, and no data leakage."""
from datetime import date
import json
import math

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
    pd.DataFrame({'Customer_ID': customer_ids, 'name': ['Shop'] * len(customer_ids), 'city': ['Pune'] * len(customer_ids)}).to_csv(
        customers_path, index=False
    )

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


def test_builds_3m_features_target_and_prevents_leakage(tmp_path):
    # C1 buys in Jan (P1, P2), Feb (P2), Mar (P3), and Apr (P4).
    # C2 only has a CANCELLED order in Feb and a RETURNED order in Apr -> counts as 0 everywhere.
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
    assert out_p.exists()
    loaded = pd.read_parquet(out_p)
    assert list(loaded.columns) == COLUMNS
    assert df.equals(loaded)

    # April for C1: uses Jan-Mar only (3 orders, 9 units, 1500 value, 3 distinct products: P1, P2, P3)
    # April order O4 (9999) must NOT leak into April's features, and sets buys_next_month = 1.
    c1_apr = loaded[(loaded['customer_id'] == 'C1') & (loaded['forecast_month'] == '2025-04')].iloc[0]
    assert c1_apr['orders_3m'] == 3
    assert c1_apr['units_3m'] == 9
    assert c1_apr['value_3m'] == 1500
    assert c1_apr['distinct_products_3m'] == 3
    assert c1_apr['recency_days'] == (date(2025, 3, 31) - date(2025, 3, 20)).days
    assert c1_apr['buys_next_month'] == 1

    # May for C1: uses Feb-Apr (O2, O3, O4), Jan O1 drops out, buys_next_month = 0.
    c1_may = loaded[(loaded['customer_id'] == 'C1') & (loaded['forecast_month'] == '2025-05')].iloc[0]
    assert c1_may['orders_3m'] == 3
    assert c1_may['units_3m'] == 16
    assert c1_may['value_3m'] == 10999
    assert c1_may['distinct_products_3m'] == 3  # P2, P3, P4
    assert c1_may['buys_next_month'] == 0

    # C2 had only CANCELLED/RETURNED orders -> 0 orders, NaN recency, target 0
    c2_apr = loaded[(loaded['customer_id'] == 'C2') & (loaded['forecast_month'] == '2025-04')].iloc[0]
    assert c2_apr['orders_3m'] == 0
    assert c2_apr['value_3m'] == 0
    assert c2_apr['units_3m'] == 0
    assert c2_apr['distinct_products_3m'] == 0
    assert math.isnan(c2_apr['recency_days'])
    assert c2_apr['buys_next_month'] == 0


def test_stops_if_not_enough_complete_months(tmp_path):
    orders_rows = [('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 1, 100)]
    events = [_placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 100}])]
    orders_p, cust_p, ev_p, cov_p = _write_inputs(tmp_path, orders_rows, ['C1'], events, ['2025-01', '2025-02', '2025-03'])

    with pytest.raises(BadInput, match='need more than 3 complete months'):
        build_customer_month(orders_p, cust_p, ev_p, cov_p, tmp_path / 'out.parquet')


def test_customer_month_keys_are_unique_even_with_duplicate_customer_rows(tmp_path):
    orders_rows = [('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 1, 100)]
    events = [_placed('E1', 'O1', 'C1', '2025-01-10T05:00:00Z', [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 100}])]
    orders_p, cust_p, ev_p, cov_p = _write_inputs(
        tmp_path,
        orders_rows,
        ['C1', 'C1', 'C2'],
        events,
        ['2025-01', '2025-02', '2025-03', '2025-04', '2025-05'],
    )
    df = build_customer_month(orders_p, cust_p, ev_p, cov_p, tmp_path / 'cm.parquet')
    assert not df.duplicated(subset=['customer_id', 'forecast_month']).any()
    assert len(df) == 4  # 2 unique customers x 2 forecast months
