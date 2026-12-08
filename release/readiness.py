from dispatch.register import list_pending_orders
from service import Conflict


class PendingReturns(Conflict):
    code = 'PENDING_RETURNS'


def require_ready(db, book_id):
    pending = list_pending_orders(db, book_id)
    if pending:
        raise PendingReturns('Some issued work orders have not been returned',
                             pending_order_ids=[record.permit.order_id for record in pending])
