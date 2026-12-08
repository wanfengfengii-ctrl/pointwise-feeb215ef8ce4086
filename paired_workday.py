"""Run the oral-history workday over the existing loopback fixtures."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.support import (BOOK, Workday, catalog, choice, confirm, listening,
                           order_data, publish, read_edition, receive, resource)

SIDES = ('east', 'west')
REQUEST = {
    'book_id': BOOK, 'request_id': 'joint-morning',
    'east': dict(chapter_id='A', preferred_parent='B', fallback_parent='C'),
    'west': dict(chapter_id='B', preferred_parent='A', fallback_parent='R'),
}


def expect(client, method, path, data=None, *, status=200, **options):
    actual, body = client.request(method, path, data, **options)
    if actual != status:
        raise AssertionError(f'{method} {path}: expected {status}, got {actual}: {body}')
    return body


def baseline():
    with Workday() as day:
        with day.office() as office:
            initial = office.ok('POST', '/sample', {})
            east_permit = office.ok('POST', '/orders', order_data('east-v1', 'east', 'A', ['B', 'C']))
            west_permit = office.ok('POST', '/orders', order_data('west-v1', 'west', 'B', ['A', 'R']))
            assert (east_permit['approved'], west_permit['approved']) == (['B', 'C'], ['R'])
        with day.desk('east') as east:
            receive(east, east_permit)
            east_receipt = confirm(east, east_permit, 'C')
        with day.desk('west') as west:
            receive(west, west_permit)
            problem = expect(west, 'POST', '/confirmations', choice(west_permit, 'A'), status=400)
            assert problem['error'] == 'UNPERMITTED_CHOICE'
        with day.office() as office:
            assert catalog(office) == initial
    return dict(east=east_receipt['parent_id'], west=west_permit['approved'],
                error=problem['error'], revision=initial['revision'])


@contextmanager
def peer_link(peer, drop_reply):
    """Relay loopback traffic and optionally discard a reply after receiving it."""
    dropped = []

    class Relay(BaseHTTPRequestHandler):
        def forward(self):
            size = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(size) if size else None
            headers = {'Content-Type': self.headers.get('Content-Type', 'application/json')}
            with closing(HTTPConnection('127.0.0.1', peer.port, timeout=4)) as link:
                link.request(self.command, self.path, body, headers)
                with link.getresponse() as response:
                    code = response.status
                    payload = response.read()
                    content_type = response.getheader('Content-Type', 'application/json')
            if drop_reply(self.command, self.path, code):
                dropped.append((self.command, self.path, code))
                self.close_connection = True
                return
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = forward
        do_POST = forward

    with listening(ThreadingHTTPServer(('127.0.0.1', 0), Relay)) as client:
        yield client, dropped


def action(pair_id, side, target, **options):
    return dict(pair_id=pair_id, parent_id=REQUEST[side][target + '_parent'], **options)


def read_receipt(client, pair_id):
    return client.ok('GET', resource('paired-intakes', pair_id))['receipt']


def suppress_peer_reply(day, pair_id, side):
    other = SIDES[1 - SIDES.index(side)]
    with day.desk(side) as requester, day.desk(other) as peer:
        with peer_link(peer, lambda method, path, status: 200 <= status < 300) as (relay, dropped):
            data = action(pair_id, side, 'preferred', peer_port=relay.port)
            status, _ = requester.request('POST', '/paired-confirmations', data, discard_body=True)
            assert status in (200, 202, 409), (side, status)
        if status == 202:
            assert read_receipt(requester, pair_id) is None
    return dict(requester=side, status=status, dropped=dropped)


def online_choices(day, pair_id, mode):
    with day.desk('east') as east, day.desk('west') as west:
        clients = dict(east=east, west=west)
        preferences = {
            'east': action(pair_id, 'east', 'preferred', peer_port=west.port),
            'west': action(pair_id, 'west', 'preferred', peer_port=east.port),
        }

        def try_preferred(side):
            status, _ = clients[side].request('POST', '/paired-confirmations', preferences[side],
                                              discard_body=True)
            assert status in (200, 202, 409), (side, status)
            return status

        if mode == 'contest':
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(try_preferred, side) for side in SIDES]
                statuses = [future.result() for future in futures]
            assert statuses.count(200) <= 1, statuses
        else:
            chosen = mode.removesuffix('-first')
            for _ in range(8):
                status = try_preferred(chosen)
                if status != 202:
                    break
            assert status == 200, (chosen, status)

    receipts = {}
    for side in SIDES:
        with day.desk(side) as client:
            receipts[side] = read_receipt(client, pair_id)
    winners = [side for side, receipt in receipts.items() if receipt is not None]
    assert len(winners) <= 1, receipts
    if mode != 'contest':
        assert winners == [mode.removesuffix('-first')], receipts
    for side in SIDES:
        with day.desk(side) as client:
            target = 'preferred' if side in winners else 'fallback'
            receipt = client.ok('POST', '/paired-confirmations', action(pair_id, side, target))
            if side in winners:
                assert receipt == receipts[side]
            receipts[side] = receipt
    return receipts


def offline_choices(day, pair_id, mode):
    east_choice = action(pair_id, 'east', 'fallback')
    with day.desk('east') as east:
        expect(east, 'POST', '/paired-confirmations', east_choice, discard_body=True)
    with day.desk('east') as east:
        original = read_receipt(east, pair_id)
        east_receipt = east.ok('POST', '/paired-confirmations', east_choice)
        assert east_receipt == original and east_receipt['parent_id'] == 'C'
        changed = action(pair_id, 'east', 'preferred')
        expect(east, 'POST', '/paired-confirmations', changed, status=409)
    with day.desk('west') as west:
        options = dict(peer_receipt=east_receipt) if mode == 'offline' else {}
        target = 'preferred' if mode == 'offline' else 'fallback'
        west_choice = action(pair_id, 'west', target, **options)
        west_receipt = west.ok('POST', '/paired-confirmations', west_choice)
        assert west_receipt['parent_id'] == REQUEST['west'][target + '_parent']
    return dict(east=east_receipt, west=west_receipt)


def paired(mode):
    with Workday() as day:
        with day.office() as office:
            initial = office.ok('POST', '/sample', {})
            morning = publish(office, 'paired-before')
            all_compatible = dict(REQUEST, request_id='all-compatible',
                                  west=dict(REQUEST['west'], preferred_parent='C'))
            expect(office, 'POST', '/paired-orders', all_compatible, status=409)
            issue = office.ok('POST', '/paired-orders', REQUEST)
            pair_id = issue['pair_id']
            permits = issue['permits']
            assert set(permits) == set(SIDES), issue
            assert office.ok('POST', '/paired-orders', REQUEST) == issue
            expect(office, 'POST', '/orders', order_data('overlap', 'east', 'C', ['R']), status=409)
        for side in SIDES:
            with day.desk(side) as client:
                expect(client, 'POST', '/intakes', {'permit': permits[side]}, status=409)
                client.ok('POST', '/paired-intakes', {'permit': permits[side]})
                assert read_receipt(client, pair_id) is None
                ordinary_choice = choice(permits[side], REQUEST[side]['fallback_parent'])
                expect(client, 'POST', '/confirmations', ordinary_choice, status=409)

        fault = None
        if mode.startswith('fault-'):
            fault = suppress_peer_reply(day, pair_id, mode.removeprefix('fault-'))
        if mode in ('offline', 'both-fallback'):
            receipts = offline_choices(day, pair_id, mode)
        else:
            receipts = online_choices(day, pair_id, 'contest' if fault else mode)

        with day.office() as office:
            assert catalog(office) == initial
            publish_request = dict(book_id=BOOK, request_id='paired-after')
            order = SIDES if mode in ('both-fallback', 'east-first') else tuple(reversed(SIDES))
            first, last = order
            expected_parents = dict(initial['edges'])
            for offset, side in enumerate(order, 2):
                receipt = receipts[side]
                assert receipt['pair_id'] == pair_id and receipt['desk_id'] == side
                assert receipt['chapter_id'] == REQUEST[side]['chapter_id']
                legacy = dict(permit=permits[side], receipt=receipt)
                expect(office, 'POST', '/returns', legacy, status=409)
                if side == first:
                    altered = dict(receipt, pair_id=pair_id + '-other')
                    expect(office, 'POST', '/paired-returns', dict(pair_id=pair_id, receipt=altered), status=409)
                    assert catalog(office) == initial
                data = dict(pair_id=pair_id, receipt=receipt)
                returned = office.ok('POST', '/paired-returns', data)
                assert returned == dict(revision=offset, receipt=receipt)
                assert office.ok('POST', '/paired-returns', data) == returned
                current = catalog(office)
                assert current['revision'] == offset and current['root'] == 'R'
                expected_parents[receipt['chapter_id']] = receipt['parent_id']
                assert dict(current['edges']) == expected_parents, current
                if side == first:
                    problem = expect(office, 'POST', '/editions', publish_request, status=409)
                    assert problem['error'] == 'PENDING_RETURNS' and 'edition_id' not in problem
            after = office.ok('POST', '/editions', publish_request)
            expected_order = ['C', 'B', 'A'] if receipts['east']['parent_id'] == 'B' else ['C', 'A', 'B']
            assert after['reading_order'] == expected_order, after
            actual_sources = {(s['confirmation_id'], s['parent_id'], s['returned_revision'])
                              for s in after['sources']}
            assert actual_sources == {
                (receipts[first]['confirmation_id'], receipts[first]['parent_id'], 2),
                (receipts[last]['confirmation_id'], receipts[last]['parent_id'], 3),
            }, after
        with day.office() as office:
            assert read_edition(office, after['edition_id']) == after
            assert read_edition(office, morning['edition_id']) == morning
            assert office.ok('POST', '/paired-orders', REQUEST) == issue
    return dict(pair_id=pair_id, receipts={side: r['parent_id'] for side, r in receipts.items()},
                prefix=first, old=morning['reading_order'], new=after['reading_order'],
                sources=after['sources'], fault=fault)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('baseline', 'offline', 'both-fallback', 'east-first',
                                         'west-first', 'contest', 'fault-east', 'fault-west'))
    args = parser.parse_args()
    result = baseline() if args.mode == 'baseline' else paired(args.mode)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
