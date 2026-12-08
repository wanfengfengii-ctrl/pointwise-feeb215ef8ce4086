import json
from dataclasses import asdict, dataclass, replace

from service import fields, json_text, positive_integer, sign, signature_matches, text


@dataclass(frozen=True)
class DeskReceipt:
    confirmation_id: str
    order_id: str
    book_id: str
    desk_id: str
    chapter_id: str
    issued_revision: int
    parent_id: str
    permit_seal: str
    seal: str


def _body(receipt):
    document = asdict(receipt)
    del document['seal']
    return document


def make_receipt(key, permit, parent_id):
    receipt = DeskReceipt(
        confirmation_id=f'confirmation:{permit.order_id}',
        order_id=permit.order_id,
        book_id=permit.book_id,
        desk_id=permit.desk_id,
        chapter_id=permit.chapter_id,
        issued_revision=permit.issued_revision,
        parent_id=parent_id,
        permit_seal=permit.seal,
        seal='',
    )
    return replace(receipt, seal=sign(key, 'desk-receipt', _body(receipt)))


def verify_receipt(key, receipt):
    return signature_matches(key, 'desk-receipt', _body(receipt), receipt.seal)


def encode_receipt(receipt):
    return asdict(receipt)


def decode_receipt(data):
    names = ('confirmation_id', 'order_id', 'book_id', 'desk_id', 'chapter_id',
             'parent_id', 'permit_seal', 'seal')
    fields(data, *names, 'issued_revision')
    return DeskReceipt(**{name: text(data[name], name) for name in names},
                       issued_revision=positive_integer(data['issued_revision'], 'issued_revision'))


def load_receipt(db, desk_id, order_id):
    row = db.execute('''
        SELECT receipt_json FROM desk_receipts WHERE desk_id = ? AND order_id = ?
    ''', (desk_id, order_id)).fetchone()
    return decode_receipt(json.loads(row['receipt_json'])) if row is not None else None


def save_receipt(db, receipt):
    db.execute('''
        INSERT INTO desk_receipts (desk_id, order_id, receipt_json) VALUES (?, ?, ?)
    ''', (receipt.desk_id, receipt.order_id, json_text(encode_receipt(receipt))))
