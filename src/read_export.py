"""Read, validate, deduplicate, and summarise order_events.jsonl."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

RAW_EXPORT = Path('data/raw/export/order_events.jsonl')
REQUIRED_FIELDS = ('event_id', 'order_id', 'customer_id', 'ts', 'status')
LINE_FIELDS = ('product_id', 'qty', 'unit_price_inr')
STATUSES = {'PLACED', 'FULFILLED', 'CANCELLED', 'RETURNED'}


class BadInput(Exception):
    """Raised when an input file breaks a rule. Names the file and line."""


def _parse_ts(raw_ts, filename, line_no):
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        raise BadInput(f'{filename} line {line_no}: invalid timestamp {raw_ts!r}')
    try:
        dt = datetime.fromisoformat(raw_ts.strip().replace('Z', '+00:00'))
    except ValueError:
        raise BadInput(f'{filename} line {line_no}: invalid timestamp {raw_ts!r}')
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _validate_event(event, filename, line_no):
    if not isinstance(event, dict):
        raise BadInput(f'{filename} line {line_no}: expected JSON object')
    missing = [f for f in REQUIRED_FIELDS if f not in event]
    if missing:
        raise BadInput(f'{filename} line {line_no}: missing fields {missing}')

    ts = _parse_ts(event['ts'], filename, line_no)
    status = event['status']
    if status not in STATUSES:
        raise BadInput(f'{filename} line {line_no}: unknown status {status!r}')

    if status == 'PLACED':
        lines = event.get('lines')
        if not isinstance(lines, list) or not lines:
            raise BadInput(f'{filename} line {line_no}: PLACED event must have a non-empty lines list')
        for idx, item in enumerate(lines, start=1):
            if not isinstance(item, dict) or any(f not in item for f in LINE_FIELDS):
                raise BadInput(f'{filename} line {line_no}: lines[{idx}] missing fields {list(LINE_FIELDS)}')
            qty = item['qty']
            if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
                raise BadInput(f'{filename} line {line_no}: lines[{idx}] invalid qty {qty!r}')
    return ts


def read_export(path=RAW_EXPORT):
    """Read order_events.jsonl, validate rules, drop duplicate event_ids, and find latest order status."""
    path = Path(path)
    seen = set()
    events = []
    grouped = defaultdict(list)
    duplicates_skipped = 0

    with path.open('r', encoding='utf-8') as f:
        for line_no, raw in enumerate(f, start=1):
            if not raw.strip():
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise BadInput(f'{path.name} line {line_no}: malformed JSON ({exc.msg})')

            ts = _validate_event(event, path.name, line_no)
            event_id = event['event_id']
            if event_id in seen:
                duplicates_skipped += 1
                continue

            seen.add(event_id)
            events.append(event)
            grouped[event['order_id']].append((ts, line_no, event['status']))

    latest_status = {
        order_id: sorted(items, key=lambda x: (x[0], x[1]))[-1][2]
        for order_id, items in grouped.items()
    }
    return {
        'events': events,
        'latest_status': latest_status,
        'duplicates_skipped': duplicates_skipped,
    }


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW_EXPORT
    try:
        result = read_export(path)
    except BadInput as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 1
    counts = Counter(result['latest_status'].values())
    print(f"Read {len(result['events'])} unique events ({result['duplicates_skipped']} duplicates skipped).")
    print(f"Orders: {len(result['latest_status'])}")
    for status, count in sorted(counts.items()):
        print(f'  {status}: {count}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
