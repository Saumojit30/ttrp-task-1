"""End-to-end tests for AC1 and AC5 via src.run_data."""
import json

import pandas as pd
import pytest

from src.read_export import BadInput
from src.run_data import run_pipeline


def test_ac1_deduplicates_events_and_counts_only_fulfilled_orders(tmp_path):
    # AC1: Order 1 = PLACED, FULFILLED, FULFILLED (duplicate); Order 2 = PLACED, FULFILLED, RETURNED
    events = [
        {
            'event_id': 'E1',
            'order_id': 'O1',
            'customer_id': 'C1',
            'ts': '2025-01-10T05:00:00Z',
            'status': 'PLACED',
            'lines': [{'product_id': 'P1', 'qty': 2, 'unit_price_inr': 100}],
        },
        {
            'event_id': 'E2',
            'order_id': 'O1',
            'customer_id': 'C1',
            'ts': '2025-01-11T05:00:00Z',
            'status': 'FULFILLED',
        },
        {
            'event_id': 'E2',
            'order_id': 'O1',
            'customer_id': 'C1',
            'ts': '2025-01-11T05:00:00Z',
            'status': 'FULFILLED',
        },
        {
            'event_id': 'E3',
            'order_id': 'O2',
            'customer_id': 'C2',
            'ts': '2025-01-12T05:00:00Z',
            'status': 'PLACED',
            'lines': [{'product_id': 'P2', 'qty': 1, 'unit_price_inr': 200}],
        },
        {
            'event_id': 'E4',
            'order_id': 'O2',
            'customer_id': 'C2',
            'ts': '2025-01-13T05:00:00Z',
            'status': 'FULFILLED',
        },
        {
            'event_id': 'E5',
            'order_id': 'O2',
            'customer_id': 'C2',
            'ts': '2025-01-15T05:00:00Z',
            'status': 'RETURNED',
        },
    ]
    events_path = tmp_path / 'order_events.jsonl'
    events_path.write_text('\n'.join(json.dumps(e) for e in events) + '\n', encoding='utf-8')

    customers_path = tmp_path / 'customers.csv'
    pd.DataFrame({'Customer_ID': ['C1', 'C2'], 'name': ['A', 'B'], 'city': ['Pune', 'Jaipur']}).to_csv(
        customers_path, index=False
    )

    coverage_path = tmp_path / 'coverage.json'
    coverage_path.write_text(
        json.dumps({'complete_months': ['2025-01', '2025-02']}),
        encoding='utf-8',
    )

    orders_out = tmp_path / 'processed' / 'orders.parquet'
    cm_out = tmp_path / 'processed' / 'customer_month.parquet'
    report_path = tmp_path / 'reports' / 'validation_report.json'

    report = run_pipeline(
        events_path=events_path,
        customers_path=customers_path,
        coverage_path=coverage_path,
        orders_out=orders_out,
        cm_out=cm_out,
        report_path=report_path,
    )

    orders_df = pd.read_parquet(orders_out)
    assert len(orders_df) == 2
    assert orders_df.loc[orders_df['order_id'] == 'O1', 'latest_status'].iloc[0] == 'FULFILLED'
    assert orders_df.loc[orders_df['order_id'] == 'O2', 'latest_status'].iloc[0] == 'RETURNED'

    cm_df = pd.read_parquet(cm_out)
    assert list(cm_df['Customer_ID']) == ['C1']
    assert cm_df.loc[0, 'orders_1m'] == 1

    saved = json.loads(report_path.read_text(encoding='utf-8'))
    assert saved == report
    assert saved['duplicates_skipped'] == 1
    assert saved['status_counts'] == {'FULFILLED': 1, 'RETURNED': 1}


def test_ac5_bad_input_stops_names_line_and_leaves_export_unchanged(tmp_path):
    raw_content = '{"event_id": "E1"}\n{not valid json\n'
    events_path = tmp_path / 'order_events.jsonl'
    events_path.write_text(raw_content, encoding='utf-8')

    customers_path = tmp_path / 'customers.csv'
    pd.DataFrame({'Customer_ID': ['C1'], 'name': ['A'], 'city': ['Pune']}).to_csv(customers_path, index=False)
    coverage_path = tmp_path / 'coverage.json'
    coverage_path.write_text(json.dumps({'complete_months': ['2025-01']}), encoding='utf-8')

    with pytest.raises(BadInput, match='line 1'):
        run_pipeline(
            events_path=events_path,
            customers_path=customers_path,
            coverage_path=coverage_path,
            orders_out=tmp_path / 'orders.parquet',
            cm_out=tmp_path / 'cm.parquet',
            report_path=tmp_path / 'report.json',
        )

    assert events_path.read_text(encoding='utf-8') == raw_content
