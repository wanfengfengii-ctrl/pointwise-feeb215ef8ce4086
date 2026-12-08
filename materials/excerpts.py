from dataclasses import dataclass

from materials.references import MissingMaterialReference
from materials.versions import get_material_version


@dataclass(frozen=True)
class FrozenExcerpt:
    material_id: str
    version: str
    name: str
    summary: str


def read_excerpt(db, reference):
    material = get_material_version(db, reference.material_id, reference.version)
    if material is None:
        raise MissingMaterialReference(
            'Cannot prepare an excerpt for a missing material version',
            material_id=reference.material_id,
            version=reference.version,
        )
    return FrozenExcerpt(material.material_id, material.version, material.name, material.summary)
