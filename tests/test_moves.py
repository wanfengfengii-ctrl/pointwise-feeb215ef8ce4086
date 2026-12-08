import unittest

from tests.support import Workday, catalog, choice, confirm, give_back, new_book, order_data, receive, resource


class MoveTests(unittest.TestCase):
    def test_single_desk(self):
        with Workday() as day:
            with day.office() as office:
                office.ok('POST', '/sample', {})
                permit = office.ok('POST', '/orders', order_data('single', 'east', 'A', ['B']))
            with day.desk('east') as desk:
                accepted = receive(desk, permit)
                self.assertEqual(accepted['proof']['reading_order'], ['A', 'B', 'C'])
                self.assertEqual(accepted['proof']['original_parent'], 'R')
                receipt = confirm(desk, permit, 'B')
            self.assertEqual(receipt['parent_id'], 'B')
            with day.office() as office:
                self.assertEqual(catalog(office)['revision'], 1)
                result = give_back(office, permit, receipt)
                self.assertEqual(result['receipt'], receipt)
                self.assertEqual(result['revision'], 2)
                self.assertEqual(catalog(office)['reading_order'], ['B', 'A', 'C'])

    def test_append_child(self):
        with Workday() as day, day.office() as office, day.desk('east') as desk:
            office.ok('POST', '/sample', {})
            request = new_book('append', [('A', 'R'), ('B', 'R'), ('C', 'R'), ('D', 'B'), ('E', 'B')])
            before = office.ok('POST', '/catalogs', request)
            permit = office.ok('POST', '/orders', order_data('append', 'east', 'A', ['B'], 'append'))
            receive(desk, permit)
            give_back(office, permit, confirm(desk, permit, 'B'))
            after = catalog(office, 'append')
            self.assertEqual(after['reading_order'], ['B', 'D', 'E', 'A', 'C'])
            self.assertEqual([child for child, parent in after['edges'] if parent == 'B'], ['D', 'E', 'A'])
            self.assertEqual(after['chapters'], before['chapters'])

    def test_current_parent_appends(self):
        with Workday() as day, day.office() as office, day.desk('east') as desk:
            office.ok('POST', '/sample', {})
            permit = office.ok('POST', '/orders', order_data('reorder', 'east', 'A', ['R']))
            receive(desk, permit)
            give_back(office, permit, confirm(desk, permit, 'R'))
            self.assertEqual(catalog(office)['reading_order'], ['B', 'C', 'A'])

    def test_desk_intake(self):
        with Workday() as day, Workday() as other:
            with day.office() as office, other.office() as other_office:
                office.ok('POST', '/sample', {})
                other_office.ok('POST', '/sample', {})
                original = office.ok('POST', '/orders', order_data('intake', 'east', 'A', ['B']))
                different = other_office.ok('POST', '/orders', order_data('intake', 'east', 'A', ['C']))
            with day.desk('west') as desk:
                status, result = desk.request('POST', '/intakes', {'permit': original})
                self.assertEqual((status, result['error']), (409, 'INTAKE_CONFLICT'))
            with day.desk('east') as desk:
                saved = receive(desk, original)
                self.assertEqual(saved['proof']['issued_revision'], 1)
                self.assertEqual(saved['proof']['approved'], ['B'])
                receipt = confirm(desk, original, 'B')
            self.assertEqual(original['order_id'], different['order_id'])
            with day.desk('east') as desk:
                status, result = desk.request('POST', '/intakes', {'permit': different})
                self.assertEqual((status, result['error']), (409, 'INTAKE_CONFLICT'))
                self.assertEqual(desk.ok('GET', resource('intakes', original['order_id'])), saved)
                self.assertEqual(receive(desk, original), saved)
                self.assertEqual(confirm(desk, original, 'B'), receipt)

    def test_conflicting_offer(self):
        with Workday() as day, day.office() as office:
            initial = office.ok('POST', '/sample', {})
            first_request = order_data('first', 'east', 'A', ['B', 'C'])
            first = office.ok('POST', '/orders', first_request)
            status, result = office.request('POST', '/orders', order_data('second', 'west', 'B', ['A']))
            self.assertEqual((status, result['error']), (409, 'NO_COMPATIBLE_OPTIONS'))
            self.assertEqual(first['approved'], ['B', 'C'])
            self.assertEqual(office.ok('POST', '/orders', first_request), first)
            self.assertEqual(catalog(office), initial)

    def test_request_replay(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            request = order_data('replay', 'east', 'A', ['C', 'B', 'C'])
            first = office.ok('POST', '/orders', request)
            self.assertEqual(first['requested'], ['C', 'B', 'C'])
            self.assertEqual(first['approved'], ['C', 'B'])
            self.assertEqual(office.ok('POST', '/orders', request), first)
            for changed in (request | {'parents': ['B', 'C']}, request | {'desk_id': 'west'}):
                status, result = office.request('POST', '/orders', changed)
                self.assertEqual((status, result['error']), (409, 'REQUEST_CONFLICT'))
            self.assertEqual(office.ok('POST', '/orders', request), first)

    def test_receipt_recovery(self):
        with Workday() as day:
            with day.office() as office:
                office.ok('POST', '/sample', {})
                permit = office.ok('POST', '/orders', order_data('recover', 'east', 'A', ['B', 'C']))
            with day.desk('east') as desk:
                receive(desk, permit)
                status, body = desk.request('POST', '/confirmations', choice(permit, 'B'), discard_body=True)
                self.assertEqual((status, body), (200, None))
            original = day.saved_receipt('east', permit['order_id'])
            self.assertEqual(original['parent_id'], 'B')
            with day.desk('east') as desk:
                self.assertEqual(confirm(desk, permit, 'B'), original)
                status, result = desk.request('POST', '/confirmations', choice(permit, 'C'))
                self.assertEqual((status, result['error']), (409, 'CHOICE_CONFLICT'))
                self.assertEqual(confirm(desk, permit, 'B'), original)
            with day.office() as office:
                returned = give_back(office, permit, original)
                self.assertEqual(returned['revision'], 2)
                self.assertEqual(returned['receipt'], original)
            with day.office() as office:
                before_retry = catalog(office)
                self.assertEqual(give_back(office, permit, original), returned)
                self.assertEqual(catalog(office), before_retry)
                self.assertEqual(before_retry['revision'], 2)

    def test_receipt_binding(self):
        with Workday() as day, day.office() as office, day.desk('east') as east, day.desk('west') as west:
            initial = office.ok('POST', '/sample', {})
            first = office.ok('POST', '/orders', order_data('first', 'east', 'A', ['B', 'C']))
            second = office.ok('POST', '/orders', order_data('second', 'west', 'B', ['C']))
            receive(east, first)
            receive(west, second)
            first_receipt = confirm(east, first, 'B')
            second_receipt = confirm(west, second, 'C')
            for wrong in (second_receipt, first_receipt | {'parent_id': 'C'}):
                status, result = office.request('POST', '/returns', {'permit': first, 'receipt': wrong})
                self.assertEqual((status, result['error']), (409, 'RECEIPT_MISMATCH'))
                self.assertEqual(catalog(office), initial)
            status, result = office.request('POST', '/editions', {'book_id': 'river', 'request_id': 'blocked'})
            self.assertEqual((status, result['error']), (409, 'PENDING_RETURNS'))
            self.assertEqual(result['pending_order_ids'], [first['order_id'], second['order_id']])
            self.assertEqual(give_back(office, first, first_receipt)['revision'], 2)
            self.assertEqual(give_back(office, second, second_receipt)['revision'], 3)

    def test_mixed_offer(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            first = office.ok('POST', '/orders', order_data('first', 'east', 'A', ['B', 'C']))
            second = office.ok('POST', '/orders', order_data('second', 'west', 'B', ['A', 'R', 'C']))
            self.assertEqual(first['approved'], ['B', 'C'])
            self.assertEqual(second['requested'], ['A', 'R', 'C'])
            self.assertEqual(second['approved'], ['R', 'C'])

    def test_offline_permit(self):
        with Workday() as day:
            with day.office() as office:
                office.ok('POST', '/sample', {})
                office.ok('POST', '/orders', order_data('first', 'east', 'A', ['B', 'C']))
                second = office.ok('POST', '/orders', order_data('second', 'west', 'B', ['A', 'C']))
            self.assertEqual(second['approved'], ['C'])
            with day.desk('west') as desk:
                accepted = receive(desk, second)
                self.assertEqual(accepted['proof']['approved'], ['C'])
                status, result = desk.request('POST', '/confirmations', choice(second, 'A'))
                self.assertEqual((status, result['error']), (400, 'UNPERMITTED_CHOICE'))
                self.assertIsNone(day.saved_receipt('west', second['order_id']))
                receipt = confirm(desk, second, 'C')
            with day.desk('west') as desk:
                self.assertEqual(confirm(desk, second, 'C'), receipt)
                self.assertEqual(receipt['parent_id'], 'C')

    def test_compatible_returns(self):
        final_orders = []
        for first_desk in ('east', 'west'):
            with self.subTest(first_desk=first_desk), Workday() as day:
                requests = {
                    'east': order_data('first', 'east', 'A', ['B', 'C']),
                    'west': order_data('second', 'west', 'B', ['A', 'C']),
                }
                destinations = {'east': 'B', 'west': 'C'}
                with day.office() as office:
                    initial = office.ok('POST', '/sample', {})
                    permits = {desk_id: office.ok('POST', '/orders', request)
                               for desk_id, request in requests.items()}
                receipts = {}
                for desk_id, permit in permits.items():
                    with day.desk(desk_id) as desk:
                        receive(desk, permit)
                        receipts[desk_id] = confirm(desk, permit, destinations[desk_id])
                other = 'west' if first_desk == 'east' else 'east'
                with day.office() as office:
                    first_return = give_back(office, permits[first_desk], receipts[first_desk])
                    self.assertEqual(first_return, {'revision': 2, 'receipt': receipts[first_desk]})
                    middle = catalog(office)
                    if first_desk == 'east':
                        self.assertEqual(dict(middle['edges']), {'A': 'B', 'B': 'R', 'C': 'R'})
                        self.assertEqual(middle['reading_order'], ['B', 'A', 'C'])
                    else:
                        self.assertEqual(dict(middle['edges']), {'A': 'R', 'B': 'C', 'C': 'R'})
                        self.assertEqual(middle['reading_order'], ['A', 'C', 'B'])
                    self.assertEqual(middle['root'], 'R')
                    self.assertEqual(office.ok('POST', '/orders', requests[other]), permits[other])
                    last_return = give_back(office, permits[other], receipts[other])
                    self.assertEqual(last_return, {'revision': 3, 'receipt': receipts[other]})
                    final = catalog(office)
                    self.assertEqual(dict(final['edges']), {'A': 'B', 'B': 'C', 'C': 'R'})
                    self.assertEqual(final['chapters'], initial['chapters'])
                    self.assertEqual(give_back(office, permits[first_desk], receipts[first_desk]), first_return)
                    self.assertEqual(catalog(office), final)
                    final_orders.append(final['reading_order'])
        self.assertEqual(final_orders, [['C', 'B', 'A'], ['C', 'B', 'A']])
