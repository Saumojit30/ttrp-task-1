"""Tests for src.build_orders: one-row-per-order aggregation and parquet output."""
from datetime import date
import json

import pandas as pd
import pytest

from src.build_orders import COLUMNS, build_orders
from src.read_export import BadInput


def write_jsonl(tmp_path, events, name='order_events.jsonl'):
    path = tmp_path / name
    path.write_text('\n'.join(json.dumps(e) for e in events) + '\n', encoding='utf-8')
    return path


def placed_event(event_id, order_id, customer_id, ts, lines):
    return {
        'event_id': event_id,
        'order_id': order_id,
        'customer_id': customer_id,
        'ts': ts,
        'status': 'PLACED',
        'lines': lines,
    }


def status_event(event_id, order_id, customer_id, ts, status):
    return {
        'event_id': event_id,
        'order_id': order_id,
        'customer_id': customer_id,
        'ts': ts,
        'status': status,
    }


def test_builds_one_row_per_order_with_expected_columns_and_totals(tmp_path):
    events = [
        # Duplicate PLACED event should be skipped (keeps first)
        placed_event(
            'E1', 'O101', 'C1', '2025-01-01T10:00:00Z',
            [{'product_id': 'P1', 'qty': 2, 'unit_price_inr': 100}, {'product_id': 'P2', 'qty': 3, 'unit_price_inr': 50}],
        ),
        placed_event(
            'E1', 'O101', 'C1', '2025-01-01T12:00:00Z',
            [{'product_id': 'P1', 'qty': 99, 'unit_price_inr': 999}],
        ),
        status_event('E2', 'O101', 'C1', '2025-01-02T08:00:00Z', 'FULFILLED'),
        status_event('E3', 'O101', 'C1', '2025-01-05T08:00:00Z', 'RETURNED'),
        placed_event(
            'E4', 'O102', 'C2', '2025-01-01T06:00:00Z',
            [{'product_id': 'P3', 'qty': 4, 'unit_price_inr': 250}],
        ),
        status_event('E5', 'O102', 'C2', '2025-01-01T09:00:00Z', 'CANCELLED'),
    ]
    out_path = tmp_path / 'processed' / 'orders.parquet'
    df = build_orders(write_jsonl(tmp_path, events), out_path)

    assert out_path.exists()
    loaded = pd.read_parquet(out_path)
    assert list(loaded.columns) == COLUMNS
    assert len(loaded) == 2
    assert df.equals(loaded)

    o101 = loaded.loc[loaded['order_id'] == 'O101'].iloc[0]
    assert o101['customer_id'] == 'C1'
    assert o101['order_date'] == date(2025, 1, 1)
    assert o101['latest_status'] == 'RETURNED'
    assert o101['total_units'] == 5
    assert o101['total_value'] == 350

    o102 = loaded.loc[loaded['order_id'] == 'O102'].iloc[0]
    assert o102['latest_status'] == 'CANCELLED'
    assert o102['total_units'] == 4
    assert o102['total_value'] == 1000


def test_converts_utc_timestamp_to_ist_date(tmp_path):
    # AC2: 2025-03-31 20:00 UTC == 2025-04-01 01:30 IST (April, not March)
    events = [
        placed_event(
            'E1', 'O201', 'C5', '2025-03-31T20:00:00Z',
            [{'product_id': 'P1', 'qty': 1, 'unit_price_inr': 120}],
        ),
    ]
    out_path = tmp_path / 'orders.parquet'
    build_orders(write_jsonl(tmp_path, events), out_path)
    loaded = pd.read_parquet(out_path)
    assert loaded.loc[0, 'order_date'] == date(2025, 4, 1)


def test_stops_when_order_has_no_placed_event(tmp_path):
    events = [status_event('E1', 'O301', 'C9', '2025-01-03T10:00:00Z', 'CANCELLED')]
    with pytest.raises(BadInput, match='order O301 has no PLACED event'):
        build_orders(write_jsonl(tmp_path, events), tmp_path / 'orders.parquet')
