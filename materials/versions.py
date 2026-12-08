from dataclasses import dataclass


@dataclass(frozen=True)
class MaterialVersion:
    material_id: str
    version: str
    name: str
    summary: str


def initialize_material_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS material_versions (
            material_id TEXT NOT NULL,
            version TEXT NOT NULL,
            name TEXT NOT NULL,
            summary TEXT NOT NULL,
            PRIMARY KEY (material_id, version)
        )
    ''')


def insert_material_version(db, material):
    db.execute('''
        INSERT INTO material_versions (material_id, version, name, summary)
        VALUES (?, ?, ?, ?)
    ''', (material.material_id, material.version, material.name, material.summary))


def get_material_version(db, material_id, version):
    row = db.execute('''
        SELECT material_id, version, name, summary FROM material_versions
        WHERE material_id = ? AND version = ?
    ''', (material_id, version)).fetchone()
    return MaterialVersion(**dict(row)) if row is not None else None
