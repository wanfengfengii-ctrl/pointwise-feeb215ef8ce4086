from catalog.revisions import load_current_revision
from dispatch.eligibility import compatible_parents
from dispatch.permits import make_permit
from dispatch.register import find_request, list_pending_orders, record_order
from service import Conflict, Problem, array, fields, text


class RequestConflict(Conflict):
    code = 'REQUEST_CONFLICT'


class NoCompatibleOptions(Conflict):
    code = 'NO_COMPATIBLE_OPTIONS'


def issue_order(db, key, data):
    fields(data, 'book_id', 'request_id', 'desk_id', 'chapter_id', 'parents')
    book_id = text(data['book_id'], 'book_id')
    request_id = text(data['request_id'], 'request_id')
    desk_id = text(data['desk_id'], 'desk_id')
    chapter_id = text(data['chapter_id'], 'chapter_id')
    requested = tuple(text(parent, 'parent_id') for parent in array(data['parents'], 'parents'))

    previous = find_request(db, request_id)
    if previous is not None:
        permit = previous.permit
        if (book_id, desk_id, chapter_id, requested) != (
            permit.book_id, permit.desk_id, permit.chapter_id, permit.requested
        ):
            raise RequestConflict('The request already identifies a different work order')
        return permit

    current = load_current_revision(db, book_id)
    chapters = {chapter.chapter_id for chapter in current.chapters}
    if chapter_id == current.tree.root or chapter_id not in chapters:
        raise Problem('The work order must move an existing non-root chapter')
    if any(parent not in chapters for parent in requested):
        raise Problem('Every proposed parent must be a chapter of this book')

    pending = tuple(record.permit for record in list_pending_orders(db, book_id))
    if any(permit.chapter_id == chapter_id for permit in pending):
        raise NoCompatibleOptions('This chapter already has an outstanding work order')
    approved = compatible_parents(current.tree, chapter_id, requested, pending)
    if not approved:
        raise NoCompatibleOptions('None of the proposed parents can be promised')

    permit = make_permit(key, current, request_id, desk_id, chapter_id, requested, approved)
    return record_order(db, permit).permit
