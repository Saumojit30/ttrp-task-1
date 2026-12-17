"""Run the full data pipeline (orders -> customer_month -> validation_report.json)."""
import json
from pathlib import Path
import sys

from src.build_features import COVERAGE_PATH, CUSTOMERS_PATH, OUT_PATH as CM_OUT_PATH, build_customer_month
from src.build_orders import OUT_PATH as ORDERS_OUT_PATH, build_orders
from src.read_export import BadInput, RAW_EXPORT, read_export

REPORT_PATH = Path('reports/validation_report.json')


def run_pipeline(
    events_path=RAW_EXPORT,
    customers_path=CUSTOMERS_PATH,
    coverage_path=COVERAGE_PATH,
    orders_out=ORDERS_OUT_PATH,
    cm_out=CM_OUT_PATH,
    report_path=REPORT_PATH,
):
    """Run Subtasks 2-4 end-to-end and write reports/validation_report.json."""
    export_res = read_export(events_path)
    orders_df = build_orders(input_path=events_path, output_path=orders_out)
    cm_df = build_customer_month(
        orders_path=orders_out,
        customers_path=customers_path,
        events_path=events_path,
        coverage_path=coverage_path,
        output_path=cm_out,
    )

    cov = json.loads(Path(coverage_path).read_text(encoding='utf-8'))
    complete_months = sorted(cov.get('complete_months', []))
    forecast_months = sorted(cm_df['forecast_month'].unique().tolist()) if not cm_df.empty else []
    status_counts = {
        str(k): int(v)
        for k, v in orders_df['latest_status'].value_counts().sort_index().items()
    }
    pos_count = int((cm_df['buys_next_month'] == 1).sum()) if not cm_df.empty else 0
    neg_count = int((cm_df['buys_next_month'] == 0).sum()) if not cm_df.empty else 0

    report = {
        'events_read': len(export_res['events']) + export_res['duplicates_skipped'],
        'unique_events': len(export_res['events']),
        'duplicates_skipped': export_res['duplicates_skipped'],
        'orders_rows_written': len(orders_df),
        'status_counts': status_counts,
        'customer_month_rows_written': len(cm_df),
        'unique_customers': int(cm_df['Customer_ID'].nunique()) if not cm_df.empty else 0,
        'complete_months': complete_months,
        'forecast_months': forecast_months,
        'positive_target_count': pos_count,
        'negative_target_count': neg_count,
    }

    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    try:
        report = run_pipeline()
    except BadInput as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 1
    print(
        f"Read {report['events_read']} events "
        f"({report['duplicates_skipped']} duplicates skipped)."
    )
    print(f"Wrote {report['orders_rows_written']} orders to {ORDERS_OUT_PATH}.")
    print(f"Wrote {report['customer_month_rows_written']} customer-month rows to {CM_OUT_PATH}.")
    print(f"Wrote validation report to {REPORT_PATH}.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
