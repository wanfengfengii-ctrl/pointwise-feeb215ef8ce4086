from dataclasses import dataclass

from catalog.trees import reading_order
from materials.excerpts import FrozenExcerpt, read_excerpt


@dataclass(frozen=True)
class ReleaseEntry:
    chapter_id: str
    parent_id: str
    title: str
    excerpt: FrozenExcerpt

    @classmethod
    def from_storage(cls, document):
        return cls(document['chapter_id'], document['parent_id'], document['title'],
                   FrozenExcerpt(**document['excerpt']))


def build_contents(db, revision):
    chapters = {chapter.chapter_id: chapter for chapter in revision.chapters}
    parents = dict(revision.tree.edges)
    entries = []
    for chapter_id in reading_order(revision.tree):
        chapter = chapters[chapter_id]
        entries.append(ReleaseEntry(chapter_id, parents[chapter_id], chapter.title,
                                    read_excerpt(db, chapter.material)))
    return tuple(entries)
