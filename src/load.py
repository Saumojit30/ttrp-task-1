"""Working example: read the orders, check the keys, stop on bad input.

Build your own code the same way: small functions, a clear error that names the file and row, and a test for each rule.
This file is an example, not a solution: it does not build any dataset.
"""
import sys
from pathlib import Path

import pandas as pd

RAW = Path('data/raw')
STATUSES = {'FULFILLED', 'CANCELLED', 'RETURNED'}


class BadInput(Exception):
    """Raised when an input file breaks a rule. The message names the file and the row."""


def load_orders(path=RAW / 'orders.csv'):
    path = Path(path)
    orders = pd.read_csv(path, dtype={'Order_ID': str, 'Customer_ID': str, 'Status': str})
    missing = {'Order_ID', 'Customer_ID', 'Order_Date', 'Status'} - set(orders.columns)
    if missing:
        raise BadInput(f'{path.name}: missing columns {sorted(missing)}')
    dup = orders['Order_ID'].duplicated(keep='first')
    if dup.any():
        row = int(dup.idxmax()) + 2          # +1 for the header, +1 because rows count from 1
        raise BadInput(f'{path.name} row {row}: Order_ID {orders.loc[dup.idxmax(), "Order_ID"]} appears twice')
    bad = ~orders['Status'].isin(STATUSES)
    if bad.any():
        row = int(bad.idxmax()) + 2
        raise BadInput(f'{path.name} row {row}: unknown Status {orders.loc[bad.idxmax(), "Status"]!r}')
    orders['Order_Date'] = pd.to_datetime(orders['Order_Date'], format='%Y-%m-%d')
    return orders


def main():
    try:
        orders = load_orders()
    except BadInput as e:
        print(f'Stopped: {e}', file=sys.stderr)
        return 1
    print(f'{len(orders)} orders from {orders["Order_Date"].min():%d %b %Y} to {orders["Order_Date"].max():%d %b %Y}.')
    print(orders['Status'].value_counts().to_string())
    return 0


if __name__ == '__main__':
    sys.exit(main())
