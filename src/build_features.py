"""Build customer-month features and repeat-purchase target (customer_month.parquet)."""
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import sys

import pandas as pd

from src.read_export import BadInput, RAW_EXPORT, read_export

RAW = Path('data/raw')
ORDERS_PATH = Path('data/processed/orders.parquet')
CUSTOMERS_PATH = RAW / 'customers.csv'
COVERAGE_PATH = RAW / 'coverage.json'
OUT_PATH = Path('data/processed/customer_month.parquet')

COLUMNS = [
    'Customer_ID',
    'forecast_month',
    'orders_1m',
    'orders_3m',
    'orders_6m',
    'units_3m',
    'value_3m',
    'avg_order_value_3m',
    'active_months_6m',
    'days_since_last_order',
    'distinct_products_3m',
    'month_of_year',
    'buys_next_month',
]


def _month_start(month_str):
    year, month = (int(part) for part in month_str.split('-'))
    return date(year, month, 1)


def _add_months(month_start, delta):
    total = month_start.year * 12 + (month_start.month - 1) + delta
    year, month0 = divmod(total, 12)
    return date(year, month0 + 1, 1)


def _validate_complete_months(coverage_path):
    cov_path = Path(coverage_path)
    cov = json.loads(cov_path.read_text(encoding='utf-8'))
    months = sorted(cov.get('complete_months', []))
    if not months:
        raise BadInput(f'{cov_path.name}: complete_months is missing or empty')
    expected = _month_start(months[0])
    for month_str in months:
        actual = _month_start(month_str)
        if actual != expected:
            raise BadInput(
                f'{cov_path.name}: missing month {expected.strftime("%Y-%m")} in complete_months'
            )
        expected = _add_months(expected, 1)
    return months


def _load_order_products(events_path):
    """Return {order_id: set(product_id)} from validated PLACED events."""
    if events_path is None:
        return {}
    result = read_export(events_path)
    products_by_order = defaultdict(set)
    for ev in result['events']:
        if ev['status'] == 'PLACED':
            for item in ev['lines']:
                products_by_order[ev['order_id']].add(item['product_id'])
    return dict(products_by_order)


def build_customer_month(
    orders_path=ORDERS_PATH,
    customers_path=CUSTOMERS_PATH,
    events_path=RAW_EXPORT,
    coverage_path=COVERAGE_PATH,
    output_path=OUT_PATH,
):
    """Create one row per (Customer_ID, forecast_month) for active 6M customers."""
    orders = pd.read_parquet(orders_path)
    orders['order_date'] = pd.to_datetime(orders['order_date']).dt.date

    customers_df = pd.read_csv(customers_path, dtype={'Customer_ID': str})
    if 'Customer_ID' not in customers_df.columns:
        raise BadInput(f'{Path(customers_path).name}: missing Customer_ID column')
    customer_ids = sorted(customers_df['Customer_ID'].dropna().unique())

    complete_months = _validate_complete_months(coverage_path)
    products_by_order = _load_order_products(events_path)

    # Only fulfilled orders count toward repeat purchases and purchase history.
    fulfilled = orders[orders['latest_status'] == 'FULFILLED'].copy()
    orders_by_customer = defaultdict(list)
    for row in fulfilled.itertuples(index=False):
        orders_by_customer[row.customer_id].append(
            (
                row.order_date,
                int(row.total_units),
                int(row.total_value),
                products_by_order.get(row.order_id, set()),
            )
        )

    rows = []
    for forecast_month in complete_months:
        m_start = _month_start(forecast_month)
        m_end = _add_months(m_start, 1)
        w1_start = _add_months(m_start, -1)
        w3_start = _add_months(m_start, -3)
        w6_start = _add_months(m_start, -6)
        month_of_year = forecast_month.split('-')[1]

        for customer_id in customer_ids:
            cust_orders = orders_by_customer.get(customer_id, [])

            # Only include customers with >= 1 fulfilled order in the 6 months before t.
            orders_6m_list = [o for o in cust_orders if w6_start <= o[0] < m_start]
            if not orders_6m_list:
                continue

            orders_1m_list = [o for o in orders_6m_list if o[0] >= w1_start]
            orders_3m_list = [o for o in orders_6m_list if o[0] >= w3_start]

            orders_1m = len(orders_1m_list)
            orders_3m = len(orders_3m_list)
            orders_6m = len(orders_6m_list)
            units_3m = sum(o[1] for o in orders_3m_list)
            value_3m = sum(o[2] for o in orders_3m_list)
            avg_order_value_3m = (value_3m / orders_3m) if orders_3m else 0.0
            active_months_6m = len({(o[0].year, o[0].month) for o in orders_6m_list})

            last_order_date = max(o[0] for o in cust_orders if o[0] < m_start)
            days_since_last_order = (m_start - last_order_date).days

            distinct_products = set()
            for o in orders_3m_list:
                distinct_products.update(o[3])

            buys_next_month = int(any(m_start <= o[0] < m_end for o in cust_orders))

            rows.append(
                {
                    'Customer_ID': customer_id,
                    'forecast_month': forecast_month,
                    'orders_1m': orders_1m,
                    'orders_3m': orders_3m,
                    'orders_6m': orders_6m,
                    'units_3m': units_3m,
                    'value_3m': value_3m,
                    'avg_order_value_3m': avg_order_value_3m,
                    'active_months_6m': active_months_6m,
                    'days_since_last_order': days_since_last_order,
                    'distinct_products_3m': len(distinct_products),
                    'month_of_year': month_of_year,
                    'buys_next_month': buys_next_month,
                }
            )

    df = pd.DataFrame(rows, columns=COLUMNS)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    return df


def main():
    orders_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ORDERS_PATH
    customers_path = Path(sys.argv[2]) if len(sys.argv) > 2 else CUSTOMERS_PATH
    events_path = Path(sys.argv[3]) if len(sys.argv) > 3 else RAW_EXPORT
    coverage_path = Path(sys.argv[4]) if len(sys.argv) > 4 else COVERAGE_PATH
    output_path = Path(sys.argv[5]) if len(sys.argv) > 5 else OUT_PATH
    try:
        df = build_customer_month(
            orders_path=orders_path,
            customers_path=customers_path,
            events_path=events_path,
            coverage_path=coverage_path,
            output_path=output_path,
        )
    except BadInput as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 1
    pos_rate = df['buys_next_month'].mean() if len(df) else 0.0
    print(f'Wrote {len(df)} customer-month rows to {output_path}.')
    print(f'Positive target rate (buys_next_month=1): {pos_rate:.1%}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
