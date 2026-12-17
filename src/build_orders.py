"""Build one-row-per-order data/processed/orders.parquet from order_events.jsonl."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pandas as pd

from src.read_export import BadInput, RAW_EXPORT, read_export

IST = timezone(timedelta(hours=5, minutes=30))
OUT_PATH = Path('data/processed/orders.parquet')
COLUMNS = ['order_id', 'customer_id', 'order_date', 'latest_status', 'total_units', 'total_value']


def _to_utc(raw_ts):
    dt = datetime.fromisoformat(raw_ts.strip().replace('Z', '+00:00'))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def build_orders(input_path=RAW_EXPORT, output_path=OUT_PATH):
    """Aggregate validated export events into one row per order and save orders.parquet."""
    result = read_export(input_path)
    grouped = defaultdict(list)
    for event in result['events']:
        grouped[event['order_id']].append(event)

    rows = []
    for order_id, order_events in grouped.items():
        placed_events = sorted(
            (ev for ev in order_events if ev['status'] == 'PLACED'),
            key=lambda ev: _to_utc(ev['ts']),
        )
        if not placed_events:
            raise BadInput(f'{Path(input_path).name}: order {order_id} has no PLACED event')

        placed = placed_events[0]
        order_date = _to_utc(placed['ts']).astimezone(IST).date()
        total_units = sum(item['qty'] for item in placed['lines'])
        total_value = sum(item['qty'] * item['unit_price_inr'] for item in placed['lines'])

        rows.append(
            {
                'order_id': order_id,
                'customer_id': placed['customer_id'],
                'order_date': order_date,
                'latest_status': result['latest_status'][order_id],
                'total_units': total_units,
                'total_value': total_value,
            }
        )

    df = pd.DataFrame(rows, columns=COLUMNS)
    if not df.empty:
        df = df.sort_values(['order_date', 'order_id']).reset_index(drop=True)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    return df


def main():
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW_EXPORT
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT_PATH
    try:
        df = build_orders(input_path, output_path)
    except BadInput as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 1
    print(f'Wrote {len(df)} orders to {output_path}.')
    print(df['latest_status'].value_counts().sort_index().to_string())
    return 0


if __name__ == '__main__':
    sys.exit(main())
