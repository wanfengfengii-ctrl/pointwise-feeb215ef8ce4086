from release.editions import get_edition
from service import Missing


class EditionNotFound(Missing):
    code = 'EDITION_NOT_FOUND'


def read_edition(db, edition_id):
    edition = get_edition(db, edition_id)
    if edition is None:
        raise EditionNotFound('Unknown published edition', edition_id=edition_id)
    return edition.document()
