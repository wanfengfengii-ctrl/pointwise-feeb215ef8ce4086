import json
from pathlib import Path

from catalog.revisions import CatalogNotFound, create_catalog, load_current_revision
from materials.intake import register_material


SAMPLE_PATH = Path(__file__).resolve().parents[1] / 'samples' / 'workday.json'


def initialize_sample(db):
    sample = json.loads(SAMPLE_PATH.read_text(encoding='utf-8'))
    catalog = sample['catalog']
    try:
        return load_current_revision(db, catalog['book_id'])
    except CatalogNotFound:
        for material in sample['materials']:
            register_material(db, material)
        return create_catalog(db, catalog)
