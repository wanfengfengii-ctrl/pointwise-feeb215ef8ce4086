import json
from dataclasses import dataclass

from desk.receipts import DeskReceipt, decode_receipt, encode_receipt
from dispatch.permits import WorkPermit, decode_permit, encode_permit
from service import json_text


@dataclass(frozen=True)
class OrderRecord:
    sequence: int
    permit: WorkPermit


@dataclass(frozen=True)
class ReturnRecord:
    revision: int
    receipt: DeskReceipt

    def document(self):
        return {'revision': self.revision, 'receipt': encode_receipt(self.receipt)}


def initialize_dispatch_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS work_orders (
            sequence INTEGER PRIMARY KEY,
            order_id TEXT NOT NULL UNIQUE,
            request_id TEXT NOT NULL UNIQUE,
            book_id TEXT NOT NULL REFERENCES catalogs(book_id),
            permit_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS work_orders_book ON work_orders(book_id, sequence);
        CREATE TABLE IF NOT EXISTS work_returns (
            order_id TEXT PRIMARY KEY NOT NULL REFERENCES work_orders(order_id),
            revision INTEGER NOT NULL,
            receipt_json TEXT NOT NULL
        );
    ''')


def _order(row):
    if row is None:
        return None
    return OrderRecord(row['sequence'], decode_permit(json.loads(row['permit_json'])))


def find_request(db, request_id):
    return _order(db.execute('SELECT * FROM work_orders WHERE request_id = ?', (request_id,)).fetchone())


def get_order(db, order_id):
    return _order(db.execute('SELECT * FROM work_orders WHERE order_id = ?', (order_id,)).fetchone())


def record_order(db, permit):
    cursor = db.execute('''
        INSERT INTO work_orders (order_id, request_id, book_id, permit_json)
        VALUES (?, ?, ?, ?)
    ''', (permit.order_id, permit.request_id, permit.book_id, json_text(encode_permit(permit))))
    return OrderRecord(cursor.lastrowid, permit)


def list_pending_orders(db, book_id):
    rows = db.execute('''
        SELECT o.* FROM work_orders AS o
        LEFT JOIN work_returns AS r ON r.order_id = o.order_id
        WHERE o.book_id = ? AND r.order_id IS NULL ORDER BY o.sequence
    ''', (book_id,))
    return tuple(_order(row) for row in rows)


def _return(row):
    if row is None:
        return None
    return ReturnRecord(row['revision'], decode_receipt(json.loads(row['receipt_json'])))


def get_return(db, order_id):
    return _return(db.execute('SELECT * FROM work_returns WHERE order_id = ?', (order_id,)).fetchone())


def record_return(db, record):
    receipt = record.receipt
    db.execute('''
        INSERT INTO work_returns (order_id, revision, receipt_json) VALUES (?, ?, ?)
    ''', (receipt.order_id, record.revision, json_text(encode_receipt(receipt))))


def list_returns(db, book_id, through_revision):
    rows = db.execute('''
        SELECT r.* FROM work_orders AS o JOIN work_returns AS r ON r.order_id = o.order_id
        WHERE o.book_id = ? AND r.revision <= ? ORDER BY o.sequence
    ''', (book_id, through_revision))
    return tuple(_return(row) for row in rows)
