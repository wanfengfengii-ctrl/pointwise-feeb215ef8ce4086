import json
from dataclasses import asdict, dataclass

from catalog.revisions import load_current_revision
from release.contents import ReleaseEntry, build_contents
from release.provenance import EditionSource, collect_sources
from release.readiness import require_ready
from service import Conflict, json_text


class PublishConflict(Conflict):
    code = 'PUBLISH_CONFLICT'


@dataclass(frozen=True)
class Edition:
    edition_id: str
    request_id: str
    book_id: str
    revision: int
    root: str
    entries: tuple[ReleaseEntry, ...]
    sources: tuple[EditionSource, ...]

    def document(self):
        return {
            'edition_id': self.edition_id,
            'request_id': self.request_id,
            'book_id': self.book_id,
            'revision': self.revision,
            'root': self.root,
            'reading_order': [entry.chapter_id for entry in self.entries],
            'entries': [asdict(entry) for entry in self.entries],
            'sources': [asdict(source) for source in self.sources],
        }


def initialize_edition_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS editions (
            edition_id TEXT PRIMARY KEY NOT NULL,
            request_id TEXT NOT NULL UNIQUE,
            book_id TEXT NOT NULL REFERENCES catalogs(book_id),
            snapshot_json TEXT NOT NULL
        )
    ''')


def _edition(row):
    if row is None:
        return None
    data = json.loads(row['snapshot_json'])
    return Edition(
        data['edition_id'], data['request_id'], data['book_id'], data['revision'], data['root'],
        tuple(ReleaseEntry.from_storage(entry) for entry in data['entries']),
        tuple(EditionSource(**source) for source in data['sources']),
    )


def get_edition(db, edition_id):
    row = db.execute('SELECT snapshot_json FROM editions WHERE edition_id = ?', (edition_id,)).fetchone()
    return _edition(row)


def publish_edition(db, book_id, request_id):
    row = db.execute('SELECT snapshot_json FROM editions WHERE request_id = ?', (request_id,)).fetchone()
    previous = _edition(row)
    if previous is not None:
        if previous.book_id != book_id:
            raise PublishConflict('The publication request already identifies a different book')
        return previous

    current = load_current_revision(db, book_id)
    require_ready(db, book_id)
    edition = Edition(
        f'edition:{request_id}', request_id, book_id, current.revision, current.tree.root,
        build_contents(db, current), collect_sources(db, book_id, current.revision),
    )
    db.execute('''
        INSERT INTO editions (edition_id, request_id, book_id, snapshot_json) VALUES (?, ?, ?, ?)
    ''', (edition.edition_id, request_id, book_id, json_text(edition.document())))
    return edition
