from dataclasses import dataclass, replace

from catalog.trees import ChapterTree
from service import Problem, array, fields, positive_integer, sign, signature_matches, text


@dataclass(frozen=True)
class WorkPermit:
    order_id: str
    request_id: str
    book_id: str
    desk_id: str
    chapter_id: str
    issued_revision: int
    requested: tuple[str, ...]
    approved: tuple[str, ...]
    tree: ChapterTree
    seal: str


def _body(permit):
    return {
        'order_id': permit.order_id,
        'request_id': permit.request_id,
        'book_id': permit.book_id,
        'desk_id': permit.desk_id,
        'chapter_id': permit.chapter_id,
        'issued_revision': permit.issued_revision,
        'requested': list(permit.requested),
        'approved': list(permit.approved),
        **permit.tree.document(),
    }


def make_permit(key, current, request_id, desk_id, chapter_id, requested, approved):
    permit = WorkPermit(f'work:{request_id}', request_id, current.book_id, desk_id, chapter_id,
                        current.revision, tuple(requested), tuple(approved), current.tree, '')
    return replace(permit, seal=sign(key, 'work-permit', _body(permit)))


def encode_permit(permit):
    return {**_body(permit), 'seal': permit.seal}


def decode_permit(data):
    identity = ('order_id', 'request_id', 'book_id', 'desk_id', 'chapter_id')
    fields(data, *identity, 'issued_revision', 'requested', 'approved', 'root', 'edges', 'seal')
    requested = tuple(text(item, 'requested parent') for item in array(data['requested'], 'requested'))
    approved = tuple(text(item, 'approved parent') for item in array(data['approved'], 'approved'))
    if not approved or tuple(item for item in dict.fromkeys(requested) if item in approved) != approved:
        raise Problem('Approved parents must be a nonempty ordered subset of the request')
    return WorkPermit(
        **{name: text(data[name], name) for name in identity},
        issued_revision=positive_integer(data['issued_revision'], 'issued_revision'),
        requested=requested,
        approved=approved,
        tree=ChapterTree.from_document(data['root'], data['edges']),
        seal=text(data['seal'], 'seal'),
    )


def verify_permit(key, permit):
    return signature_matches(key, 'work-permit', _body(permit), permit.seal)
