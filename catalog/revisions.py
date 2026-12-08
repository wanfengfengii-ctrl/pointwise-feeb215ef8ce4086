import json
from dataclasses import asdict, dataclass

from catalog.chapters import Chapter, initialize_chapter_store, load_chapters, save_chapters, validate_chapters
from catalog.trees import ChapterTree, InvalidTree, reading_order, validate_tree
from service import Conflict, Missing, array, fields, json_text, text


class CatalogNotFound(Missing):
    code = 'CATALOG_NOT_FOUND'


class CatalogExists(Conflict):
    code = 'CATALOG_EXISTS'


@dataclass(frozen=True)
class CatalogRevision:
    book_id: str
    revision: int
    tree: ChapterTree
    chapters: tuple[Chapter, ...]

    def document(self):
        return {
            'book_id': self.book_id,
            'revision': self.revision,
            **self.tree.document(),
            'chapters': [asdict(chapter) for chapter in self.chapters],
            'reading_order': list(reading_order(self.tree)),
        }


def initialize_catalog_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS catalogs (
            book_id TEXT PRIMARY KEY NOT NULL,
            current_revision INTEGER NOT NULL CHECK (current_revision >= 1)
        );
        CREATE TABLE IF NOT EXISTS catalog_revisions (
            book_id TEXT NOT NULL REFERENCES catalogs(book_id),
            revision INTEGER NOT NULL,
            tree_json TEXT NOT NULL,
            PRIMARY KEY (book_id, revision)
        );
    ''')
    initialize_chapter_store(db)


def _save_revision(db, book_id, revision, tree):
    db.execute('''
        INSERT INTO catalog_revisions (book_id, revision, tree_json) VALUES (?, ?, ?)
    ''', (book_id, revision, json_text(tree.document())))


def create_catalog(db, data):
    fields(data, 'book_id', 'root', 'chapters', 'edges')
    book_id = text(data['book_id'], 'book_id')
    if db.execute('SELECT 1 FROM catalogs WHERE book_id = ?', (book_id,)).fetchone():
        raise CatalogExists('This book already has a formal catalog')

    tree = ChapterTree.from_document(data['root'], data['edges'])
    chapters = tuple(Chapter.from_document(item) for item in array(data['chapters'], 'chapters'))
    chapter_ids = validate_chapters(db, tree.root, chapters)
    validate_tree(tree, chapter_ids)

    db.execute('INSERT INTO catalogs (book_id, current_revision) VALUES (?, 1)', (book_id,))
    save_chapters(db, book_id, chapters)
    _save_revision(db, book_id, 1, tree)
    return load_revision(db, book_id, 1)


def load_current_revision(db, book_id):
    row = db.execute('SELECT current_revision FROM catalogs WHERE book_id = ?', (book_id,)).fetchone()
    if row is None:
        raise CatalogNotFound('Unknown book', book_id=book_id)
    return load_revision(db, book_id, row['current_revision'])


def load_revision(db, book_id, revision):
    row = db.execute('''
        SELECT tree_json FROM catalog_revisions WHERE book_id = ? AND revision = ?
    ''', (book_id, revision)).fetchone()
    if row is None:
        raise CatalogNotFound('Unknown catalog revision', book_id=book_id, revision=revision)
    document = json.loads(row['tree_json'])
    tree = ChapterTree.from_document(document['root'], document['edges'])
    return CatalogRevision(book_id, revision, tree, load_chapters(db, book_id))


def append_revision(db, current, tree):
    if tree.root != current.tree.root:
        raise InvalidTree('A move must keep the original root')
    validate_tree(tree, (chapter.chapter_id for chapter in current.chapters))
    revision = current.revision + 1
    updated = db.execute('''
        UPDATE catalogs SET current_revision = ? WHERE book_id = ? AND current_revision = ?
    ''', (revision, current.book_id, current.revision))
    if updated.rowcount != 1:
        raise Conflict('The catalog changed before this revision could be committed')
    _save_revision(db, current.book_id, revision, tree)
    return CatalogRevision(current.book_id, revision, tree, current.chapters)
