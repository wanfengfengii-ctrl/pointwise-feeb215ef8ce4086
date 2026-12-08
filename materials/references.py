from dataclasses import dataclass

from materials.versions import get_material_version
from service import Problem, fields, text


@dataclass(frozen=True)
class MaterialReference:
    material_id: str
    version: str

    @classmethod
    def from_document(cls, data):
        fields(data, 'material_id', 'version')
        return cls(text(data['material_id'], 'material_id'), text(data['version'], 'version'))


class MissingMaterialReference(Problem):
    code = 'MISSING_MATERIAL_VERSION'


def require_material_versions(db, references):
    for reference in dict.fromkeys(references):
        if get_material_version(db, reference.material_id, reference.version) is None:
            raise MissingMaterialReference(
                'The specified material version has not been registered',
                material_id=reference.material_id,
                version=reference.version,
            )
