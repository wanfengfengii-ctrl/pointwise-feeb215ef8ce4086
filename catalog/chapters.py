from dataclasses import dataclass

from materials.references import MaterialReference, require_material_versions
from service import Problem, fields, text


@dataclass(frozen=True)
class Chapter:
    chapter_id: str
    title: str
    material: MaterialReference | None

    @classmethod
    def from_document(cls, data):
        fields(data, 'chapter_id', 'title', 'material')
        material = data['material']
        return cls(
            text(data['chapter_id'], 'chapter_id'),
            text(data['title'], 'title'),
            None if material is None else MaterialReference.from_document(material),
        )


class InvalidChapter(Problem):
    code = 'INVALID_CHAPTER'


def initialize_chapter_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS chapters (
            book_id TEXT NOT NULL REFERENCES catalogs(book_id),
            chapter_id TEXT NOT NULL,
            title TEXT NOT NULL,
            material_id TEXT,
            material_version TEXT,
            PRIMARY KEY (book_id, chapter_id),
            CHECK ((material_id IS NULL) = (material_version IS NULL)),
            FOREIGN KEY (material_id, material_version)
                REFERENCES material_versions(material_id, version)
        )
    ''')


def validate_chapters(db, root, chapters):
    chapter_ids = set()
    for chapter in chapters:
        if chapter.chapter_id in chapter_ids:
            raise InvalidChapter('Chapter identifiers must be unique in the book')
        if chapter.chapter_id != root and chapter.material is None:
            raise InvalidChapter('Every non-root chapter needs a material version',
                                 chapter_id=chapter.chapter_id)
        chapter_ids.add(chapter.chapter_id)
    if root not in chapter_ids:
        raise InvalidChapter('The root chapter must be supplied')
    require_material_versions(db, (chapter.material for chapter in chapters if chapter.material))
    return chapter_ids


def save_chapters(db, book_id, chapters):
    rows = []
    for chapter in chapters:
        reference = chapter.material
        rows.append((book_id, chapter.chapter_id, chapter.title,
                     reference.material_id if reference else None,
                     reference.version if reference else None))
    db.executemany('''
        INSERT INTO chapters (book_id, chapter_id, title, material_id, material_version)
        VALUES (?, ?, ?, ?, ?)
    ''', rows)


def load_chapters(db, book_id):
    rows = db.execute('''
        SELECT chapter_id, title, material_id, material_version
        FROM chapters WHERE book_id = ? ORDER BY chapter_id
    ''', (book_id,))
    chapters = []
    for row in rows:
        reference = None
        if row['material_id'] is not None:
            reference = MaterialReference(row['material_id'], row['material_version'])
        chapters.append(Chapter(row['chapter_id'], row['title'], reference))
    return tuple(chapters)
