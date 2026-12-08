from materials.versions import MaterialVersion, get_material_version, insert_material_version
from service import Problem, fields, text


class InvalidMaterial(Problem):
    code = 'INVALID_MATERIAL'


def register_material(db, data):
    fields(data, 'material_id', 'version', 'name', 'summary')
    try:
        material = MaterialVersion(**{name: text(value, name) for name, value in data.items()})
    except Problem as error:
        raise InvalidMaterial(str(error)) from error

    previous = get_material_version(db, material.material_id, material.version)
    if previous is not None:
        if material != previous:
            raise InvalidMaterial('This material version already has different content')
        return previous

    insert_material_version(db, material)
    return material
