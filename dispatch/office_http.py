import argparse
from contextlib import closing
from dataclasses import asdict

from catalog.bootstrap import initialize_sample
from catalog.revisions import create_catalog, initialize_catalog_store, load_current_revision
from dispatch.orders import issue_order
from dispatch.permits import encode_permit
from dispatch.register import initialize_dispatch_store
from dispatch.returns import return_order
from materials.intake import register_material
from materials.versions import get_material_version, initialize_material_store
from release.editions import initialize_edition_store, publish_edition
from release.history import read_edition
from service import Missing, fields, json_server, open_store, read_key, text, transaction


def _office_route(db, key, method, path, data):
    match method, path:
        case 'POST', ['sample']:
            fields(data)
            return initialize_sample(db).document()
        case 'POST', ['materials']:
            return asdict(register_material(db, data))
        case 'GET', ['materials', material_id, version]:
            material = get_material_version(db, material_id, version)
            if material is None:
                raise Missing('Unknown material version')
            return asdict(material)
        case 'POST', ['catalogs']:
            return create_catalog(db, data).document()
        case 'GET', ['catalogs', book_id]:
            return load_current_revision(db, book_id).document()
        case 'POST', ['orders']:
            return encode_permit(issue_order(db, key, data))
        case 'POST', ['returns']:
            return return_order(db, key, data).document()
        case 'POST', ['editions']:
            fields(data, 'book_id', 'request_id')
            book_id = text(data['book_id'], 'book_id')
            request_id = text(data['request_id'], 'request_id')
            return publish_edition(db, book_id, request_id).document()
        case 'GET', ['editions', edition_id]:
            return read_edition(db, edition_id)
        case _:
            raise Missing('Unknown office endpoint')


def build_office_server(database, key, port=0):
    with closing(open_store(database)) as db:
        initialize_material_store(db)
        initialize_catalog_store(db)
        initialize_dispatch_store(db)
        initialize_edition_store(db)

    def route(method, path, data):
        with closing(open_store(database)) as db, transaction(db, write=method == 'POST'):
            return _office_route(db, key, method, path, data)

    return json_server(port, route)


def main():
    parser = argparse.ArgumentParser(description='Run the oral-history catalog office')
    parser.add_argument('--db', required=True)
    parser.add_argument('--key-file', required=True)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--sample', action='store_true')
    args = parser.parse_args()
    with build_office_server(args.db, read_key(args.key_file), args.port) as server:
        if args.sample:
            with closing(open_store(args.db)) as db, transaction(db, write=True):
                initialize_sample(db)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
