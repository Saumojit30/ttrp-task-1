"""Tests for src.read_export: small hand-made JSONL files, one test per rule."""
import json

import pytest

from src.read_export import BadInput, read_export


def write_jsonl(tmp_path, lines, name='order_events.jsonl'):
    path = tmp_path / name
    rendered = [line if isinstance(line, str) else json.dumps(line) for line in lines]
    path.write_text('\n'.join(rendered) + '\n', encoding='utf-8')
    return path


def placed_event(event_id='E1', order_id='O1', ts='2025-01-01T04:00:00Z', lines=None):
    return {
        'event_id': event_id,
        'order_id': order_id,
        'customer_id': 'C1',
        'ts': ts,
        'status': 'PLACED',
        'lines': lines if lines is not None else [{'product_id': 'P001', 'qty': 2, 'unit_price_inr': 100}],
    }


def status_event(status='FULFILLED', event_id='E2', order_id='O1', ts='2025-01-02T04:00:00Z'):
    return {
        'event_id': event_id,
        'order_id': order_id,
        'customer_id': 'C1',
        'ts': ts,
        'status': status,
    }


def test_reads_valid_events_and_finds_latest_status(tmp_path):
    path = write_jsonl(
        tmp_path,
        [
            status_event('FULFILLED', event_id='E2', order_id='O1', ts='2025-01-02T04:00:00Z'),
            placed_event(event_id='E1', order_id='O1', ts='2025-01-01T04:00:00Z'),
            placed_event(event_id='E3', order_id='O2', ts='2025-01-01T05:00:00Z'),
            status_event('CANCELLED', event_id='E4', order_id='O2', ts='2025-01-01T08:00:00Z'),
            placed_event(event_id='E5', order_id='O3', ts='2025-01-03T05:00:00Z'),
            status_event('RETURNED', event_id='E6', order_id='O3', ts='2025-01-10T05:00:00Z'),
        ],
    )
    result = read_export(path)
    assert len(result['events']) == 6
    assert result['duplicates_skipped'] == 0
    assert result['latest_status'] == {'O1': 'FULFILLED', 'O2': 'CANCELLED', 'O3': 'RETURNED'}


def test_skips_duplicate_event_ids_and_keeps_first(tmp_path):
    first = placed_event(event_id='E1', ts='2025-01-01T04:00:00Z')
    dup = placed_event(event_id='E1', ts='2025-01-01T09:00:00Z')
    second = status_event('FULFILLED', event_id='E2', ts='2025-01-02T04:00:00Z')
    result = read_export(write_jsonl(tmp_path, [first, dup, second, dup]))
    assert len(result['events']) == 2
    assert result['duplicates_skipped'] == 2
    assert result['events'][0]['ts'] == '2025-01-01T04:00:00Z'


def test_stops_on_malformed_json_with_filename_and_line(tmp_path):
    path = write_jsonl(tmp_path, [placed_event(), '', '{bad json'], name='bad.jsonl')
    with pytest.raises(BadInput, match=r'bad\.jsonl line 3: malformed JSON'):
        read_export(path)


def test_stops_on_unknown_status(tmp_path):
    path = write_jsonl(tmp_path, [placed_event(), status_event('SHIPPED')], name='bad.jsonl')
    with pytest.raises(BadInput, match=r'bad\.jsonl line 2: unknown status'):
        read_export(path)


def test_stops_on_missing_required_field(tmp_path):
    ev = placed_event()
    del ev['customer_id']
    with pytest.raises(BadInput, match=r'order_events\.jsonl line 1: missing fields'):
        read_export(write_jsonl(tmp_path, [ev]))


def test_stops_on_invalid_timestamp(tmp_path):
    with pytest.raises(BadInput, match=r'order_events\.jsonl line 1: invalid timestamp'):
        read_export(write_jsonl(tmp_path, [placed_event(ts='not-a-date')]))


def test_stops_on_placed_without_lines(tmp_path):
    ev = placed_event()
    del ev['lines']
    with pytest.raises(BadInput, match=r'order_events\.jsonl line 1: PLACED event must have a non-empty lines list'):
        read_export(write_jsonl(tmp_path, [ev]))


def test_stops_on_placed_line_missing_fields(tmp_path):
    ev = placed_event(lines=[{'product_id': 'P001', 'qty': 2}])
    with pytest.raises(BadInput, match=r'order_events\.jsonl line 1: lines\[1\] missing fields'):
        read_export(write_jsonl(tmp_path, [ev]))


@pytest.mark.parametrize('bad_qty', [0, -3, 1.5, '2', True])
def test_stops_on_invalid_qty(tmp_path, bad_qty):
    ev = placed_event(lines=[{'product_id': 'P001', 'qty': bad_qty, 'unit_price_inr': 100}])
    with pytest.raises(BadInput, match=r'order_events\.jsonl line 1: lines\[1\] invalid qty'):
        read_export(write_jsonl(tmp_path, [ev]))
