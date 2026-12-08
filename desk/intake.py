import json
from dataclasses import asdict, dataclass

from desk.proofs import DeskProof, build_proof
from dispatch.permits import WorkPermit, decode_permit, encode_permit, verify_permit
from service import Conflict, Missing, json_text


class IntakeConflict(Conflict):
    code = 'INTAKE_CONFLICT'


class IntakeNotFound(Missing):
    code = 'INTAKE_NOT_FOUND'


@dataclass(frozen=True)
class DeskIntake:
    permit: WorkPermit
    proof: DeskProof

    def document(self):
        return {'permit': encode_permit(self.permit), 'proof': asdict(self.proof)}


def _find_intake(db, desk_id, order_id):
    row = db.execute('''
        SELECT permit_json, proof_json FROM desk_intakes WHERE desk_id = ? AND order_id = ?
    ''', (desk_id, order_id)).fetchone()
    if row is None:
        return None
    return DeskIntake(decode_permit(json.loads(row['permit_json'])),
                      DeskProof.from_storage(json.loads(row['proof_json'])))


def load_intake(db, desk_id, order_id):
    intake = _find_intake(db, desk_id, order_id)
    if intake is None:
        raise IntakeNotFound('This desk has not accepted the work order', order_id=order_id)
    return intake


def accept_order(db, key, desk_id, permit):
    if permit.desk_id != desk_id or not verify_permit(key, permit):
        raise IntakeConflict('The permit is not an authentic order for this desk')
    previous = _find_intake(db, desk_id, permit.order_id)
    if previous is not None:
        if previous.permit != permit:
            raise IntakeConflict('The desk already holds a different original for this order')
        return previous

    intake = DeskIntake(permit, build_proof(permit))
    document = intake.document()
    db.execute('''
        INSERT INTO desk_intakes (desk_id, order_id, permit_json, proof_json)
        VALUES (?, ?, ?, ?)
    ''', (desk_id, permit.order_id, json_text(document['permit']), json_text(document['proof'])))
    return intake
