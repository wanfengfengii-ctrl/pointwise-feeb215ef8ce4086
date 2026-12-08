from dataclasses import dataclass

from dispatch.register import list_returns


@dataclass(frozen=True)
class EditionSource:
    order_id: str
    desk_id: str
    chapter_id: str
    parent_id: str
    confirmation_id: str
    issued_revision: int
    returned_revision: int


def collect_sources(db, book_id, revision):
    sources = []
    for record in list_returns(db, book_id, revision):
        receipt = record.receipt
        sources.append(EditionSource(receipt.order_id, receipt.desk_id, receipt.chapter_id,
                                     receipt.parent_id, receipt.confirmation_id,
                                     receipt.issued_revision, record.revision))
    return tuple(sources)
