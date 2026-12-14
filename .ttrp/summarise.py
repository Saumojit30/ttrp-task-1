"""Summarise the generated data and pipeline outputs for TTRP."""
import json
from pathlib import Path

from data_sha import data_sha


def dataset(path):
    import pandas as pd

    df = pd.read_parquet(path)
    df['forecast_month'] = df['forecast_month'].astype(str)
    columns = list(df.columns)
    for name in ('buys_next_month', 'orders_3m', 'units_3m', 'value_3m'):
        df[name]
    months = {}
    for month, group in df.groupby('forecast_month'):
        months[month] = dict(rows=len(group), ones=int(group['buys_next_month'].sum()),
                             orders_3m=int(group['orders_3m'].sum()), units_3m=int(group['units_3m'].sum()),
                             value_3m=round(float(group['value_3m'].sum()), 2))
    return dict(columns=columns, months=months)


def splits(paths):
    import pandas as pd

    result = dict(months={}, rows={}, ones={})
    for name, path in paths.items():
        df = pd.read_parquet(path)
        result['months'][name] = sorted(df['forecast_month'].astype(str).unique())
        result['rows'][name] = len(df)
        result['ones'][name] = int(df['buys_next_month'].sum())
    return result


def read_summary(read, source):
    try:
        return read(source)
    except Exception as exc:
        return {'error': f'{type(exc).__name__}: {str(exc)[:200]}'}


if __name__ == '__main__':
    raw = Path('data/raw')
    processed = Path('data/processed/customer_month.parquet')
    paths = {name: Path(f'data/splits/{name}.parquet') for name in ('train', 'validation')}
    paths['test'] = Path('data/sealed/test_labels.parquet')
    digest = None
    try:
        if raw.is_dir():
            digest = data_sha(raw)
    except OSError:
        pass
    result = dict(v=1, data_sha=digest,
                  dataset=read_summary(dataset, processed) if processed.is_file() else None,
                  splits=read_summary(splits, paths) if all(p.is_file() for p in paths.values()) else None)
    print('TTRP-OUTPUTS ' + json.dumps(result, sort_keys=True, separators=(',', ':')))
