"""Describe the processed dataset, reconcile against raw data, and write reports."""
from datetime import date
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from src.read_export import BadInput

RAW = Path('data/raw')
ORDERS_PATH = Path('data/processed/orders.parquet')
CM_PATH = Path('data/processed/customer_month.parquet')
RAW_ORDERS_PATH = RAW / 'orders.csv'
RAW_ITEMS_PATH = RAW / 'order_items.csv'
COVERAGE_PATH = RAW / 'coverage.json'
DESCRIBE_JSON_PATH = Path('reports/describe.json')
DESCRIBE_MD_PATH = Path('reports/describe.md')


def _next_month(month_str):
    year, month = (int(p) for p in month_str.split('-'))
    if month == 12:
        return date(year + 1, 1, 1).strftime('%Y-%m')
    return date(year, month + 1, 1).strftime('%Y-%m')


def _raw_monthly_totals(raw_orders_path, raw_items_path):
    orders_csv = pd.read_csv(raw_orders_path, dtype={'Order_ID': str, 'Customer_ID': str, 'Status': str})
    items_csv = pd.read_csv(raw_items_path, dtype={'Order_ID': str, 'Product_ID': str})
    items_csv['line_value'] = items_csv['Quantity'] * items_csv['Unit_Price_INR']
    order_vals = items_csv.groupby('Order_ID', as_index=False)['line_value'].sum()
    merged = orders_csv.merge(order_vals, on='Order_ID', how='left')
    merged['line_value'] = merged['line_value'].fillna(0).astype('int64')
    merged['month'] = merged['Order_Date'].str.slice(0, 7)
    return merged


def reconcile_months(
    orders_df,
    cm_df,
    raw_orders_path=RAW_ORDERS_PATH,
    raw_items_path=RAW_ITEMS_PATH,
    coverage_path=COVERAGE_PATH,
):
    """Compare monthly orders, customers, and total_value between processed and raw data.

    Raises BadInput naming the month if orders or total_value mismatch in any complete month.
    """
    complete_months = sorted(json.loads(Path(coverage_path).read_text(encoding='utf-8')).get('complete_months', []))
    if not complete_months:
        raise BadInput(f'{Path(coverage_path).name}: complete_months is missing or empty')

    raw_df = _raw_monthly_totals(raw_orders_path, raw_items_path)
    orders_df = orders_df.copy()
    orders_df['month'] = pd.to_datetime(orders_df['order_date']).dt.strftime('%Y-%m')

    monthly = []
    for month in complete_months:
        ds_m = orders_df[orders_df['month'] == month]
        raw_m = raw_df[raw_df['month'] == month]

        ds_orders = int(len(ds_m))
        ds_customers = int(ds_m['customer_id'].nunique())
        ds_value = int(ds_m['total_value'].sum())

        raw_orders = int(len(raw_m))
        raw_customers = int(raw_m['Customer_ID'].nunique())
        raw_value = int(raw_m['line_value'].sum())

        if ds_orders != raw_orders or ds_value != raw_value:
            raise BadInput(
                f'month {month} mismatch: dataset(orders={ds_orders}, value={ds_value}) '
                f'!= raw(orders={raw_orders}, value={raw_value})'
            )

        # Also verify customer_month.parquet orders_1m matches prior month fulfilled orders.
        cm_next = cm_df[cm_df['forecast_month'] == _next_month(month)] if not cm_df.empty else cm_df
        if not cm_next.empty:
            ful_m = ds_m[ds_m['latest_status'] == 'FULFILLED']
            if int(cm_next['orders_1m'].sum()) != int(len(ful_m)):
                raise BadInput(
                    f'month {month} mismatch: customer_month orders_1m={int(cm_next["orders_1m"].sum())} '
                    f'!= fulfilled orders={int(len(ful_m))}'
                )

        monthly.append(
            {
                'month': month,
                'dataset': {'orders': ds_orders, 'customers': ds_customers, 'total_value': ds_value},
                'raw': {'orders': raw_orders, 'customers': raw_customers, 'total_value': raw_value},
            }
        )

    return monthly


def _label_fulfilled_orders(orders_df):
    """Return fulfilled orders with 'month' (YYYY-MM) and 'segment' ('new' or 'returning')."""
    ful = orders_df[orders_df['latest_status'] == 'FULFILLED'].copy()
    ful['month'] = pd.to_datetime(ful['order_date']).dt.strftime('%Y-%m')
    first_month = ful.groupby('customer_id')['month'].transform('min')
    ful['segment'] = np.where(ful['month'] == first_month, 'new', 'returning')
    return ful


def _summarize_values(values):
    if len(values) == 0:
        return {'orders': 0, 'median': None, 'q25': None, 'q75': None, 'iqr': None}
    q25, median, q75 = np.percentile(values, [25, 50, 75])
    return {
        'orders': int(len(values)),
        'median': round(float(median), 2),
        'q25': round(float(q25), 2),
        'q75': round(float(q75), 2),
        'iqr': round(float(q75 - q25), 2),
    }


def compute_new_vs_returning(orders_df, complete_months):
    """Calculate monthly median and IQR of order value for new vs returning customers."""
    ful = _label_fulfilled_orders(orders_df)
    results = []
    for month in complete_months:
        m_df = ful[ful['month'] == month]
        new_df = m_df[m_df['segment'] == 'new']
        ret_df = m_df[m_df['segment'] == 'returning']

        new_stats = _summarize_values(new_df['total_value'].to_numpy(dtype=float))
        new_stats['customers'] = int(new_df['customer_id'].nunique())

        ret_stats = _summarize_values(ret_df['total_value'].to_numpy(dtype=float))
        ret_stats['customers'] = int(ret_df['customer_id'].nunique())

        results.append({'month': month, 'new': new_stats, 'returning': ret_stats})
    return results


def bootstrap_median_diff(orders_df, n_boot=2000, seed=42):
    """95% cluster bootstrap CI for (median returning - median new) resampling customers."""
    ful = _label_fulfilled_orders(orders_df)
    new_all = ful.loc[ful['segment'] == 'new', 'total_value'].to_numpy(dtype=float)
    ret_all = ful.loc[ful['segment'] == 'returning', 'total_value'].to_numpy(dtype=float)
    if len(new_all) == 0 or len(ret_all) == 0:
        raise BadInput('bootstrap requires at least one new and one returning fulfilled order')

    observed_diff = float(np.median(ret_all) - np.median(new_all))

    # Group all orders per customer so resampling keeps each customer's orders together.
    customer_groups = []
    for _, grp in ful.groupby('customer_id', sort=True):
        c_new = grp.loc[grp['segment'] == 'new', 'total_value'].to_numpy(dtype=float)
        c_ret = grp.loc[grp['segment'] == 'returning', 'total_value'].to_numpy(dtype=float)
        customer_groups.append((c_new, c_ret))

    n_customers = len(customer_groups)
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        chosen = rng.integers(0, n_customers, size=n_customers)
        b_new = np.concatenate([customer_groups[i][0] for i in chosen])
        b_ret = np.concatenate([customer_groups[i][1] for i in chosen])
        if len(b_new) > 0 and len(b_ret) > 0:
            diffs.append(float(np.median(b_ret) - np.median(b_new)))

    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    return {
        'observed_diff': round(observed_diff, 2),
        'ci_low': round(float(ci_low), 2),
        'ci_high': round(float(ci_high), 2),
        'n_boot': int(n_boot),
        'seed': int(seed),
        'n_customers': int(n_customers),
    }


def _render_markdown(monthly, new_vs_returning, bootstrap):
    lines = [
        '# Dataset Description',
        '',
        '## 1. Monthly Reconciliation',
        '',
        f'All {len(monthly)} complete months in `coverage.json` matched the raw CSVs (`orders.csv` and `order_items.csv`) on order count and total value.',
        '',
        '| Month | Orders (Dataset / Raw) | Customers (Dataset / Raw) | Total Value INR (Dataset / Raw) |',
        '| --- | ---: | ---: | ---: |',
    ]
    for row in monthly:
        d, r = row['dataset'], row['raw']
        lines.append(
            f"| {row['month']} | {d['orders']} / {r['orders']} | "
            f"{d['customers']} / {r['customers']} | {d['total_value']:,} / {r['total_value']:,} |"
        )

    lines.extend(
        [
            '',
            '## 2. New vs. Returning Fulfilled Order Value (Monthly)',
            '',
            'New customers are those placing their first fulfilled order in that month; returning customers had an earlier fulfilled order.',
            '',
            '| Month | New Orders | New Median (IQR) | Returning Orders | Returning Median (IQR) |',
            '| --- | ---: | ---: | ---: | ---: |',
        ]
    )
    for row in new_vs_returning:
        n, rt = row['new'], row['returning']
        n_txt = f"{n['median']:,.2f} ({n['iqr']:,.2f})" if n['median'] is not None else '—'
        r_txt = f"{rt['median']:,.2f} ({rt['iqr']:,.2f})" if rt['median'] is not None else '—'
        lines.append(f"| {row['month']} | {n['orders']} | {n_txt} | {rt['orders']} | {r_txt} |")

    ci_low, ci_high = bootstrap['ci_low'], bootstrap['ci_high']
    crosses_zero = ci_low <= 0 <= ci_high
    certainty_note = (
        'The 95% interval includes 0, so the data is consistent with little or no difference in typical order value between the two groups.'
        if crosses_zero
        else 'The 95% interval does not include 0, so the observed difference in median order value is unlikely to be due to sampling noise alone.'
    )

    lines.extend(
        [
            '',
            '## 3. Whole-Year Median Difference (Returning minus New)',
            '',
            f"- **Observed difference in median order value:** `{bootstrap['observed_diff']:,.2f}` INR",
            f"- **95% customer-cluster bootstrap interval ({bootstrap['n_boot']} resamples of {bootstrap['n_customers']} customers, seed={bootstrap['seed']}):** `[{ci_low:,.2f}, {ci_high:,.2f}]` INR",
            f'- **What this shows:** {certainty_note}',
            '- **Scope note:** These figures describe observed patterns in past orders only; they do not establish that customer tenure or repeat status causes higher or lower order values.',
            '',
        ]
    )
    return '\n'.join(lines)


def run_describe(
    orders_path=ORDERS_PATH,
    cm_path=CM_PATH,
    raw_orders_path=RAW_ORDERS_PATH,
    raw_items_path=RAW_ITEMS_PATH,
    coverage_path=COVERAGE_PATH,
    json_out=DESCRIBE_JSON_PATH,
    md_out=DESCRIBE_MD_PATH,
    n_boot=2000,
    seed=42,
):
    orders_df = pd.read_parquet(orders_path)
    cm_df = pd.read_parquet(cm_path)

    monthly = reconcile_months(
        orders_df=orders_df,
        cm_df=cm_df,
        raw_orders_path=raw_orders_path,
        raw_items_path=raw_items_path,
        coverage_path=coverage_path,
    )
    complete_months = [row['month'] for row in monthly]
    new_vs_returning = compute_new_vs_returning(orders_df, complete_months)
    bootstrap = bootstrap_median_diff(orders_df, n_boot=n_boot, seed=seed)

    report = {
        'monthly_reconciliation': monthly,
        'new_vs_returning': new_vs_returning,
        'bootstrap_median_diff': bootstrap,
    }
    json_out = Path(json_out)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')

    md_out = Path(md_out)
    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text(_render_markdown(monthly, new_vs_returning, bootstrap), encoding='utf-8')
    return report


def main():
    try:
        report = run_describe()
    except BadInput as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 1
    b = report['bootstrap_median_diff']
    print(f"Reconciled {len(report['monthly_reconciliation'])} months.")
    print(
        f"Median diff (returning - new): {b['observed_diff']} INR "
        f"(95% CI: [{b['ci_low']}, {b['ci_high']}])"
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
