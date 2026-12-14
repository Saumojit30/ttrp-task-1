"""Example tests: small hand-made files in a temporary folder, one test per rule."""
import pytest

from src.load import BadInput, load_orders

HEADER = 'Order_ID,Customer_ID,Order_Date,Status\n'


def write(tmp_path, body):
    p = tmp_path / 'orders.csv'
    p.write_text(HEADER + body, encoding='utf-8')
    return p


def test_reads_good_orders(tmp_path):
    orders = load_orders(write(tmp_path, 'O1,C1,2025-01-05,FULFILLED\nO2,C1,2025-02-01,CANCELLED\n'))
    assert list(orders['Order_ID']) == ['O1', 'O2']
    assert str(orders['Order_Date'].dtype).startswith('datetime64')


def test_stops_on_duplicate_order_id_and_names_the_row(tmp_path):
    with pytest.raises(BadInput, match='row 3'):
        load_orders(write(tmp_path, 'O1,C1,2025-01-05,FULFILLED\nO1,C2,2025-01-06,FULFILLED\n'))


def test_stops_on_unknown_status(tmp_path):
    with pytest.raises(BadInput, match='unknown Status'):
        load_orders(write(tmp_path, 'O1,C1,2025-01-05,SHIPPED\n'))


def test_starter_data_loads():
    orders = load_orders()
    assert len(orders) > 1000
