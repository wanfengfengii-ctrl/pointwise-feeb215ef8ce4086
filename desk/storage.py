from service import Conflict, open_store, text, transaction


class DeskStoreConflict(Conflict):
    code = 'DESK_STORE_CONFLICT'


def open_desk_store(path):
    return open_store(path)


def initialize_desk_store(db, desk_id):
    text(desk_id, 'desk_id')
    db.executescript('''
        CREATE TABLE IF NOT EXISTS desk_identity (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            desk_id TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS desk_intakes (
            desk_id TEXT NOT NULL REFERENCES desk_identity(desk_id),
            order_id TEXT NOT NULL,
            permit_json TEXT NOT NULL,
            proof_json TEXT NOT NULL,
            PRIMARY KEY (desk_id, order_id)
        );
        CREATE TABLE IF NOT EXISTS desk_receipts (
            desk_id TEXT NOT NULL,
            order_id TEXT NOT NULL,
            receipt_json TEXT NOT NULL,
            PRIMARY KEY (desk_id, order_id),
            FOREIGN KEY (desk_id, order_id) REFERENCES desk_intakes(desk_id, order_id)
        );
    ''')
    with transaction(db, write=True):
        db.execute('INSERT OR IGNORE INTO desk_identity VALUES (1, ?)', (desk_id,))
        original = db.execute('SELECT desk_id FROM desk_identity WHERE singleton = 1').fetchone()
        if original['desk_id'] != desk_id:
            raise DeskStoreConflict('This database belongs to a different desk')
