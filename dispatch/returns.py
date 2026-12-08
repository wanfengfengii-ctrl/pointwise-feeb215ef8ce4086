from catalog.moves import apply_move
from catalog.revisions import append_revision, load_current_revision
from desk.receipts import decode_receipt, verify_receipt
from dispatch.permits import decode_permit
from dispatch.register import ReturnRecord, get_order, get_return, record_return
from service import Conflict, fields


class ReceiptMismatch(Conflict):
    code = 'RECEIPT_MISMATCH'


def _validate_receipt(key, permit, receipt):
    expected = (permit.order_id, permit.book_id, permit.desk_id, permit.chapter_id,
                permit.issued_revision, permit.seal, f'confirmation:{permit.order_id}')
    actual = (receipt.order_id, receipt.book_id, receipt.desk_id, receipt.chapter_id,
              receipt.issued_revision, receipt.permit_seal, receipt.confirmation_id)
    if (actual != expected or receipt.parent_id not in permit.approved
            or not verify_receipt(key, receipt)):
        raise ReceiptMismatch('The first receipt does not match this work order and its permit')


def return_order(db, key, data):
    fields(data, 'permit', 'receipt')
    permit = decode_permit(data['permit'])
    receipt = decode_receipt(data['receipt'])
    original = get_order(db, permit.order_id)
    if original is None or original.permit != permit:
        raise ReceiptMismatch('The work order differs from the issued original')
    _validate_receipt(key, permit, receipt)

    previous = get_return(db, permit.order_id)
    if previous is not None:
        if previous.receipt != receipt:
            raise ReceiptMismatch('This order already has a different returned receipt')
        return previous

    current = load_current_revision(db, permit.book_id)
    moved = apply_move(current.tree, permit.chapter_id, receipt.parent_id)
    revision = append_revision(db, current, moved)
    record = ReturnRecord(revision.revision, receipt)
    record_return(db, record)
    return record
