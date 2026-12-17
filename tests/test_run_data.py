"""End-to-end test for src.run_data and validation_report.json."""
import json

import pandas as pd

from src.run_data import run_pipeline


def test_run_pipeline_writes_outputs_and_validation_report(tmp_path):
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
            'event_id': 'E3',
            'order_id': 'O2',
            'customer_id': 'C1',
            'ts': '2025-04-05T05:00:00Z',
            'status': 'PLACED',
            'lines': [{'product_id': 'P2', 'qty': 1, 'unit_price_inr': 200}],
        },
        {
            'event_id': 'E4',
            'order_id': 'O2',
            'customer_id': 'C1',
            'ts': '2025-04-06T05:00:00Z',
            'status': 'FULFILLED',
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
        json.dumps({'complete_months': ['2025-01', '2025-02', '2025-03', '2025-04']}),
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

    assert orders_out.exists()
    assert cm_out.exists()
    assert report_path.exists()

    saved = json.loads(report_path.read_text(encoding='utf-8'))
    assert saved == report
    assert saved['events_read'] == 5
    assert saved['unique_events'] == 4
    assert saved['duplicates_skipped'] == 1
    assert saved['orders_rows_written'] == 2
    assert saved['status_counts'] == {'FULFILLED': 2}
    assert saved['customer_month_rows_written'] == 2
    assert saved['forecast_months'] == ['2025-04']
    assert saved['positive_target_count'] == 1
    assert saved['negative_target_count'] == 1
