"""Tests for src.describe covering AC1, AC2, AC3, and AC4."""
from datetime import date
import json

import pandas as pd
import pytest

from src.describe import bootstrap_median_diff, compute_new_vs_returning, run_describe
from src.read_export import BadInput


def _write_describe_inputs(tmp_path, orders_rows, cm_rows, raw_orders_rows, raw_items_rows, months):
    orders_p = tmp_path / 'orders.parquet'
    pd.DataFrame(
        orders_rows,
        columns=['order_id', 'customer_id', 'order_date', 'latest_status', 'total_units', 'total_value'],
    ).to_parquet(orders_p, index=False)

    cm_p = tmp_path / 'customer_month.parquet'
    pd.DataFrame(
        cm_rows,
        columns=['Customer_ID', 'forecast_month', 'orders_1m'],
    ).to_parquet(cm_p, index=False)

    raw_orders_p = tmp_path / 'orders.csv'
    pd.DataFrame(
        raw_orders_rows,
        columns=['Order_ID', 'Customer_ID', 'Order_Date', 'Status'],
    ).to_csv(raw_orders_p, index=False)

    raw_items_p = tmp_path / 'order_items.csv'
    pd.DataFrame(
        raw_items_rows,
        columns=['Order_ID', 'Product_ID', 'Quantity', 'Unit_Price_INR'],
    ).to_csv(raw_items_p, index=False)

    cov_p = tmp_path / 'coverage.json'
    cov_p.write_text(json.dumps({'complete_months': months}), encoding='utf-8')
    return orders_p, cm_p, raw_orders_p, raw_items_p, cov_p


def test_ac1_reconciles_matching_months(tmp_path):
    orders_p, cm_p, raw_o, raw_i, cov_p = _write_describe_inputs(
        tmp_path,
        orders_rows=[
            ('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 2, 500),
            ('O2', 'C1', date(2025, 2, 15), 'FULFILLED', 1, 300),
        ],
        cm_rows=[('C1', '2025-02', 1)],
        raw_orders_rows=[
            ('O1', 'C1', '2025-01-10', 'FULFILLED'),
            ('O2', 'C1', '2025-02-15', 'FULFILLED'),
        ],
        raw_items_rows=[
            ('O1', 'P1', 2, 250),
            ('O2', 'P2', 1, 300),
        ],
        months=['2025-01', '2025-02'],
    )
    report = run_describe(
        orders_path=orders_p,
        cm_path=cm_p,
        raw_orders_path=raw_o,
        raw_items_path=raw_i,
        coverage_path=cov_p,
        json_out=tmp_path / 'describe.json',
        md_out=tmp_path / 'describe.md',
        n_boot=100,
    )
    assert report['monthly_reconciliation'] == [
        {
            'month': '2025-01',
            'dataset': {'orders': 1, 'customers': 1, 'total_value': 500},
            'raw': {'orders': 1, 'customers': 1, 'total_value': 500},
        },
        {
            'month': '2025-02',
            'dataset': {'orders': 1, 'customers': 1, 'total_value': 300},
            'raw': {'orders': 1, 'customers': 1, 'total_value': 300},
        },
    ]


def test_ac1_stops_and_names_month_on_mismatch(tmp_path):
    orders_p, cm_p, raw_o, raw_i, cov_p = _write_describe_inputs(
        tmp_path,
        orders_rows=[('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 2, 500)],
        cm_rows=[],
        raw_orders_rows=[('O1', 'C1', '2025-01-10', 'FULFILLED')],
        raw_items_rows=[('O1', 'P1', 2, 999)],  # value mismatch: 1998 != 500
        months=['2025-01'],
    )
    with pytest.raises(BadInput, match='2025-01'):
        run_describe(
            orders_path=orders_p,
            cm_path=cm_p,
            raw_orders_path=raw_o,
            raw_items_path=raw_i,
            coverage_path=cov_p,
            json_out=tmp_path / 'describe.json',
            md_out=tmp_path / 'describe.md',
        )


def test_ac2_new_vs_returning_median_and_iqr_for_one_month():
    # Jan: C1, C2, C3 place fulfilled orders -> returning in Feb.
    # Feb:
    #   returning: C1 (200), C2 (400), C3 (600) -> median=400, q25=300, q75=500, iqr=200
    #   new: C4 (100), C5 (300), C6 (500) -> median=300, q25=200, q75=400, iqr=200
    #   C7 has a RETURNED order in Feb -> excluded from fulfilled stats.
    orders_df = pd.DataFrame(
        [
            ('O1', 'C1', date(2025, 1, 5), 'FULFILLED', 1, 100),
            ('O2', 'C2', date(2025, 1, 6), 'FULFILLED', 1, 100),
            ('O3', 'C3', date(2025, 1, 7), 'FULFILLED', 1, 100),
            ('O4', 'C1', date(2025, 2, 5), 'FULFILLED', 1, 200),
            ('O5', 'C2', date(2025, 2, 6), 'FULFILLED', 1, 400),
            ('O6', 'C3', date(2025, 2, 7), 'FULFILLED', 1, 600),
            ('O7', 'C4', date(2025, 2, 8), 'FULFILLED', 1, 100),
            ('O8', 'C5', date(2025, 2, 9), 'FULFILLED', 1, 300),
            ('O9', 'C6', date(2025, 2, 10), 'FULFILLED', 1, 500),
            ('O10', 'C7', date(2025, 2, 11), 'RETURNED', 1, 9999),
        ],
        columns=['order_id', 'customer_id', 'order_date', 'latest_status', 'total_units', 'total_value'],
    )
    res = compute_new_vs_returning(orders_df, ['2025-01', '2025-02'])
    feb = res[1]
    assert feb['month'] == '2025-02'
    assert feb['new'] == {'orders': 3, 'median': 300.0, 'q25': 200.0, 'q75': 400.0, 'iqr': 200.0, 'customers': 3}
    assert feb['returning'] == {'orders': 3, 'median': 400.0, 'q25': 300.0, 'q75': 500.0, 'iqr': 200.0, 'customers': 3}


def test_ac3_bootstrap_is_reproducible_and_clusters_by_customer():
    orders_df = pd.DataFrame(
        [
            ('O1', 'C1', date(2025, 1, 5), 'FULFILLED', 1, 100),
            ('O2', 'C1', date(2025, 2, 5), 'FULFILLED', 1, 500),
            ('O3', 'C2', date(2025, 1, 6), 'FULFILLED', 1, 200),
            ('O4', 'C2', date(2025, 2, 6), 'FULFILLED', 1, 600),
            ('O5', 'C3', date(2025, 2, 7), 'FULFILLED', 1, 150),
        ],
        columns=['order_id', 'customer_id', 'order_date', 'latest_status', 'total_units', 'total_value'],
    )
    r1 = bootstrap_median_diff(orders_df, n_boot=500, seed=42)
    r2 = bootstrap_median_diff(orders_df, n_boot=500, seed=42)
    assert r1 == r2
    assert r1['n_customers'] == 3
    assert r1['ci_low'] <= r1['observed_diff'] <= r1['ci_high']


def test_ac4_writes_reports_without_causal_claims(tmp_path):
    orders_p, cm_p, raw_o, raw_i, cov_p = _write_describe_inputs(
        tmp_path,
        orders_rows=[
            ('O1', 'C1', date(2025, 1, 10), 'FULFILLED', 2, 500),
            ('O2', 'C1', date(2025, 2, 15), 'FULFILLED', 1, 700),
            ('O3', 'C2', date(2025, 2, 20), 'FULFILLED', 1, 300),
        ],
        cm_rows=[('C1', '2025-02', 1)],
        raw_orders_rows=[
            ('O1', 'C1', '2025-01-10', 'FULFILLED'),
            ('O2', 'C1', '2025-02-15', 'FULFILLED'),
            ('O3', 'C2', '2025-02-20', 'FULFILLED'),
        ],
        raw_items_rows=[
            ('O1', 'P1', 2, 250),
            ('O2', 'P2', 1, 700),
            ('O3', 'P3', 1, 300),
        ],
        months=['2025-01', '2025-02'],
    )
    json_out = tmp_path / 'describe.json'
    md_out = tmp_path / 'describe.md'
    run_describe(
        orders_path=orders_p,
        cm_path=cm_p,
        raw_orders_path=raw_o,
        raw_items_path=raw_i,
        coverage_path=cov_p,
        json_out=json_out,
        md_out=md_out,
        n_boot=200,
        seed=42,
    )
    assert json_out.exists()
    md_text = md_out.read_text(encoding='utf-8')
    assert '95% customer-cluster bootstrap interval' in md_text
    assert 'because' not in md_text.lower()
