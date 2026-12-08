from dataclasses import dataclass

from catalog.trees import InvalidTree, reading_order


@dataclass(frozen=True)
class DeskProof:
    issued_revision: int
    chapter_id: str
    original_parent: str
    approved: tuple[str, ...]
    reading_order: tuple[str, ...]

    @classmethod
    def from_storage(cls, document):
        return cls(document['issued_revision'], document['chapter_id'], document['original_parent'],
                   tuple(document['approved']), tuple(document['reading_order']))


def build_proof(permit):
    tree = permit.tree
    parents = dict(tree.edges)
    if permit.chapter_id not in parents:
        raise InvalidTree('The moved chapter cannot be located in the original proof')
    chapter_ids = parents.keys() | {tree.root}
    if any(parent not in chapter_ids for parent in permit.requested):
        raise InvalidTree('A proposed parent cannot be located in the original proof')
    return DeskProof(permit.issued_revision, permit.chapter_id, parents[permit.chapter_id],
                     permit.approved, reading_order(tree))
