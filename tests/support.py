import json
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import quote

from desk.local_http import build_desk_server
from desk.receipts import encode_receipt, load_receipt
from desk.storage import open_desk_store
from dispatch.office_http import build_office_server


BOOK = 'river'
SAMPLE_KEY = bytes(range(32))


def resource(collection, identity):
    return f'/{collection}/{quote(identity, safe="")}'


class Client:
    def __init__(self, port):
        self.port = port

    def request(self, method, path, data=None, *, discard_body=False):
        payload = None if data is None else json.dumps(data).encode('utf-8')
        with closing(HTTPConnection('127.0.0.1', self.port, timeout=5)) as connection:
            connection.request(method, path, payload, {'Content-Type': 'application/json'})
            with connection.getresponse() as response:
                if discard_body:
                    return response.status, None
                return response.status, json.loads(response.read())

    def ok(self, method, path, data=None):
        status, payload = self.request(method, path, data)
        if status != 200:
            raise AssertionError(f'{method} {path}: HTTP {status}, {payload}')
        return payload


@contextmanager
def listening(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        try:
            yield Client(server.server_port)
        finally:
            server.shutdown()
            thread.join()


class Workday(TemporaryDirectory):
    def __init__(self):
        super().__init__(prefix='qinghe-')
        self.directory = Path(self.name)
        self._desk_paths = {}

    def __enter__(self):
        return self

    def office(self):
        return listening(build_office_server(self.directory / 'office.sqlite', SAMPLE_KEY))

    def desk_path(self, desk_id):
        if desk_id not in self._desk_paths:
            self._desk_paths[desk_id] = self.directory / f'desk-{len(self._desk_paths) + 1}.sqlite'
        return self._desk_paths[desk_id]

    def desk(self, desk_id):
        return listening(build_desk_server(self.desk_path(desk_id), desk_id, SAMPLE_KEY))

    def saved_receipt(self, desk_id, order_id):
        with closing(open_desk_store(self.desk_path(desk_id))) as db:
            receipt = load_receipt(db, desk_id, order_id)
        return None if receipt is None else encode_receipt(receipt)


def order_data(request_id, desk_id, chapter_id, parents, book_id=BOOK):
    return {'request_id': request_id, 'desk_id': desk_id, 'chapter_id': chapter_id,
            'parents': list(parents), 'book_id': book_id}


def choice(permit, parent_id):
    return {'order_id': permit['order_id'], 'parent_id': parent_id}


def confirm(desk, permit, parent_id):
    return desk.ok('POST', '/confirmations', choice(permit, parent_id))


def receive(desk, permit):
    return desk.ok('POST', '/intakes', {'permit': permit})


def give_back(office, permit, receipt):
    return office.ok('POST', '/returns', {'permit': permit, 'receipt': receipt})


def catalog(office, book_id=BOOK):
    return office.ok('GET', resource('catalogs', book_id))


def publish(office, request_id, book_id=BOOK):
    return office.ok('POST', '/editions', {'book_id': book_id, 'request_id': request_id})


def read_edition(office, edition_id):
    return office.ok('GET', resource('editions', edition_id))


def chapter(chapter_id, material_id='voice-a', version='v1'):
    reference = None if material_id is None else {'material_id': material_id, 'version': version}
    return {'chapter_id': chapter_id, 'title': f'章 {chapter_id}', 'material': reference}


def new_book(book_id, edges):
    chapter_ids = dict.fromkeys(child for child, _ in edges)
    return {'book_id': book_id, 'root': 'R', 'edges': [list(edge) for edge in edges],
            'chapters': [chapter('R', None)] + [chapter(child) for child in chapter_ids]}
