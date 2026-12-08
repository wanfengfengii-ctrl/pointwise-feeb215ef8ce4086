import argparse
from contextlib import closing

from desk.choices import confirm_choice
from desk.intake import accept_order, load_intake
from desk.receipts import encode_receipt
from desk.storage import initialize_desk_store, open_desk_store
from dispatch.permits import decode_permit
from service import Missing, fields, json_server, read_key, text, transaction


def build_desk_server(database, desk_id, key, port=0):
    with closing(open_desk_store(database)) as db:
        initialize_desk_store(db, desk_id)

    def route(method, path, data):
        with closing(open_desk_store(database)) as db, transaction(db, write=method == 'POST'):
            match method, path:
                case 'POST', ['intakes']:
                    fields(data, 'permit')
                    intake = accept_order(db, key, desk_id, decode_permit(data['permit']))
                    return intake.document()
                case 'GET', ['intakes', order_id]:
                    return load_intake(db, desk_id, order_id).document()
                case 'POST', ['confirmations']:
                    fields(data, 'order_id', 'parent_id')
                    order_id = text(data['order_id'], 'order_id')
                    parent_id = text(data['parent_id'], 'parent_id')
                    receipt = confirm_choice(db, key, desk_id, order_id, parent_id)
                    return encode_receipt(receipt)
                case _:
                    raise Missing('Unknown desk endpoint')

    return json_server(port, route)


def main():
    parser = argparse.ArgumentParser(description='Run one offline editing desk')
    parser.add_argument('--db', required=True)
    parser.add_argument('--desk', required=True)
    parser.add_argument('--key-file', required=True)
    parser.add_argument('--port', type=int, default=8001)
    args = parser.parse_args()
    with build_desk_server(args.db, args.desk, read_key(args.key_file), args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
