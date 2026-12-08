from desk.intake import load_intake
from desk.receipts import load_receipt, make_receipt, save_receipt
from service import Conflict, Problem


class UnpermittedChoice(Problem):
    code = 'UNPERMITTED_CHOICE'


class ChoiceConflict(Conflict):
    code = 'CHOICE_CONFLICT'


def confirm_choice(db, key, desk_id, order_id, parent_id):
    permit = load_intake(db, desk_id, order_id).permit
    previous = load_receipt(db, desk_id, order_id)
    if previous is not None:
        if previous.parent_id != parent_id:
            raise ChoiceConflict('The first confirmation has already fixed a different parent')
        return previous

    if parent_id not in permit.approved:
        raise UnpermittedChoice('The issued permit does not approve this parent')
    receipt = make_receipt(key, permit, parent_id)
    save_receipt(db, receipt)
    return receipt
