import hashlib
import hmac
import json
import sqlite3
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Problem(Exception):
    status = 400
    code = 'BAD_INPUT'

    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details

    def document(self):
        return {'error': self.code, 'message': str(self), **self.details}


class Conflict(Problem):
    status = 409
    code = 'CONFLICT'


class Missing(Problem):
    status = 404
    code = 'NOT_FOUND'


def fields(value, *required):
    if not isinstance(value, dict) or set(value) != set(required):
        raise Problem('Expected exactly these fields: ' + ', '.join(required))
    return value


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise Problem(f'{label} must be a nonblank string')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise Problem(f'{label} must be valid Unicode') from error
    return value


def array(value, label):
    if not isinstance(value, list):
        raise Problem(f'{label} must be an array')
    return value


def positive_integer(value, label):
    if type(value) is not int or value < 1:
        raise Problem(f'{label} must be a positive integer')
    return value


def json_text(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sign(key, purpose, document):
    message = f'{purpose}\n{json_text(document)}'.encode('ascii')
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def signature_matches(key, purpose, document, signature):
    expected = sign(key, purpose, document).encode('ascii')
    return hmac.compare_digest(expected, signature.encode('utf-8'))


def read_key(path):
    key = bytes.fromhex(Path(path).read_text(encoding='ascii').strip())
    if len(key) != 32:
        raise ValueError('The installation key must contain 32 bytes in hexadecimal')
    return key


def open_store(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def json_server(port, route):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.respond('GET')

        def do_POST(self):
            self.respond('POST')

        def respond(self, method):
            try:
                path = self.request_path()
                body = self.read_document() if method == 'POST' else None
                result = route(method, path, body)
                status = 200
            except Problem as error:
                result = error.document()
                status = error.status

            payload = json_text(result).encode('ascii')
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def request_path(self):
            try:
                raw = urlsplit(self.path).path.strip('/')
                return [unquote(part, errors='strict') for part in raw.split('/')]
            except (ValueError, UnicodeError) as error:
                raise Problem('Invalid request path') from error

        def read_document(self):
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length <= 0:
                    raise ValueError('empty request body')
                return json.loads(self.rfile.read(length).decode('utf-8'))
            except (ValueError, UnicodeError, RecursionError) as error:
                raise Problem('Expected a UTF-8 JSON body') from error

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)
