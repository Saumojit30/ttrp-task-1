"""Report batch and HTTP scoring checks for the TTRP hand-in."""
import csv
import hashlib
from http.client import HTTPException
import json
import os
import signal
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def target(name):
    return subprocess.run(['make', '-n', name], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=10).returncode == 0


def probability(value):
    try:
        return 0 <= float(value) <= 1
    except (ValueError, TypeError):
        return False


def score_csv():
    try:
        process = subprocess.run(['make', 'score'], timeout=300)
    except subprocess.TimeoutExpired:
        return {'error': 'make score timed out'}, {}
    if process.returncode:
        return {'error': 'make score failed'}, {}
    try:
        with open('reports/scores.csv', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != ['Customer_ID', 'forecast_month', 'p_buy']:
                raise ValueError('columns')
            rows = list(reader)
        scores = {row['Customer_ID']: row['p_buy'] for row in rows}
        return {
            'months': sorted({row['forecast_month'] for row in rows}),
            'rows': len(rows),
            'dups': len(rows) - len(scores),
            'ids_sha': hashlib.sha256('\n'.join(sorted(scores)).encode('utf-8')).hexdigest(),
            'p_ok': all(probability(row['p_buy']) for row in rows),
        }, scores
    except (OSError, UnicodeError, csv.Error, ValueError, TypeError):
        return {'error': 'reports/scores.csv missing or wrong columns'}, {}


def request(path, payload=None, timeout=10):
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    req = Request('http://127.0.0.1:8000' + path, data=body,
                  headers={'Content-Type': 'application/json'} if body is not None else {})
    try:
        with urlopen(req, timeout=timeout) as response:
            try:
                return response.status, json.loads(response.read())
            except (ValueError, TypeError):
                return response.status, None
    except HTTPError as exc:
        return exc.code, None
    except (URLError, OSError, HTTPException):
        return 0, None


def matches(payload, ids, scores):
    if not isinstance(payload, dict) or payload.get('forecast_month') != '2026-01':
        return 0
    items = payload.get('scores')
    if not isinstance(items, list):
        return 0
    count = 0
    for cid, item in zip(ids, items):
        if not isinstance(item, dict) or item.get('Customer_ID') != cid:
            continue
        try:
            count += abs(float(item['p_buy']) - float(scores[cid])) <= 1e-6
        except (KeyError, ValueError, TypeError):
            continue
    return count


def serve(scores):
    ids = sorted(scores, key=lambda cid: hashlib.sha256(f'ttrp:{cid}'.encode()).hexdigest())[:5]
    Path('reports').mkdir(exist_ok=True)
    with open('reports/serve.log', 'w', encoding='utf-8') as log:
        process = subprocess.Popen(['make', 'serve'], start_new_session=True, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                status, body = request('/health', timeout=min(10, max(.01, deadline-time.monotonic())))
                if status == 200 and isinstance(body, dict) and body.get('ok') is True:
                    break
                if process.poll() is not None:
                    return {'health': False}
                time.sleep(max(0, min(1, deadline-time.monotonic())))
            else:
                return {'health': False}
            start = time.monotonic()
            status, body = request('/score', {'customers': ids})
            elapsed = int((time.monotonic()-start)*1000)
            return {'health': True, 'checked': len(ids),
                    'matched': matches(body, ids, scores) if status == 200 else 0,
                    'bad_input': request('/score', {'customers': 'x'})[0],
                    'unknown': request('/score', {'customers': ['TTRP-NOBODY']})[0],
                    'ms': elapsed}
        finally:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()


def main():
    result = {'v': 1, 'score': None, 'serve': None}
    try:
        if target('score'):
            result['score'], scores = score_csv()
            if 'error' not in result['score'] and target('serve'):
                result['serve'] = serve(scores)
    except Exception:
        if result['score'] is None:
            result['score'] = {'error': 'make score failed'}
        else:
            result['serve'] = {'health': False}
    print('TTRP-DEPLOY ' + json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    main()
