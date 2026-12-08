import unittest

from tests.support import Workday, catalog, confirm, give_back, order_data, publish, read_edition, receive


class ReleaseTests(unittest.TestCase):
    def test_pending_release(self):
        with Workday() as day, day.office() as office, day.desk('east') as east, day.desk('west') as west:
            office.ok('POST', '/sample', {})
            old = publish(office, 'morning')
            a = office.ok('POST', '/orders', order_data('a', 'east', 'A', ['B', 'C']))
            b = office.ok('POST', '/orders', order_data('b', 'west', 'B', ['A', 'C']))
            receive(east, a)
            receive(west, b)
            a_receipt = confirm(east, a, 'B')
            b_receipt = confirm(west, b, 'C')
            request = {'book_id': 'river', 'request_id': 'afternoon'}
            status, pending = office.request('POST', '/editions', request)
            self.assertEqual((status, pending['error']), (409, 'PENDING_RETURNS'))
            self.assertEqual(pending['pending_order_ids'], [a['order_id'], b['order_id']])
            give_back(office, b, b_receipt)
            status, partial = office.request('POST', '/editions', request)
            self.assertEqual((status, partial['error']), (409, 'PENDING_RETURNS'))
            self.assertEqual(partial['pending_order_ids'], [a['order_id']])
            self.assertNotIn('edition_id', partial)
            self.assertEqual(office.request('GET', '/editions/edition%3Aafternoon')[0], 404)
            self.assertEqual(read_edition(office, old['edition_id']), old)
            self.assertEqual(publish(office, 'morning'), old)
            give_back(office, a, a_receipt)
            ready = office.ok('POST', '/editions', request)
            self.assertEqual(ready['revision'], 3)
            self.assertEqual(ready['reading_order'], ['C', 'B', 'A'])
            self.assertEqual([source['confirmation_id'] for source in ready['sources']],
                             [a_receipt['confirmation_id'], b_receipt['confirmation_id']])
            self.assertEqual([source['returned_revision'] for source in ready['sources']], [3, 2])
            self.assertEqual(office.ok('POST', '/editions', request), ready)

    def test_frozen_edition(self):
        with Workday() as day:
            with day.office() as office, day.desk('east') as desk:
                office.ok('POST', '/sample', {})
                first = office.ok('POST', '/orders', order_data('old-a', 'east', 'A', ['B']))
                receive(desk, first)
                old_receipt = confirm(desk, first, 'B')
                give_back(office, first, old_receipt)
                old = publish(office, 'old')
                self.assertEqual(old['reading_order'], ['B', 'A', 'C'])
                old_entry = old['entries'][1]
                self.assertEqual(old_entry['chapter_id'], 'A')
                self.assertEqual(old_entry['excerpt'], {
                    'material_id': 'voice-a', 'version': 'v1', 'name': '码头初班',
                    'summary': '整理员记录清晨渡船启航、摆渡人报站及最早一班的上船次序。',
                })
                self.assertEqual(old['sources'], [{
                    'order_id': first['order_id'], 'desk_id': 'east', 'chapter_id': 'A',
                    'parent_id': 'B', 'confirmation_id': old_receipt['confirmation_id'],
                    'issued_revision': 1, 'returned_revision': 2,
                }])
                office.ok('POST', '/materials', {
                    'material_id': 'voice-a', 'version': 'v2', 'name': '码头复查', 'summary': '晚班复查。',
                })
                second = office.ok('POST', '/orders', order_data('new-a', 'east', 'A', ['C']))
                receive(desk, second)
                new_receipt = confirm(desk, second, 'C')
                give_back(office, second, new_receipt)
                new = publish(office, 'new')
                self.assertEqual(new['reading_order'], ['B', 'C', 'A'])
                self.assertEqual(new['entries'][2]['excerpt'], old_entry['excerpt'])
                self.assertEqual([source['confirmation_id'] for source in new['sources']],
                                 [old_receipt['confirmation_id'], new_receipt['confirmation_id']])
            with day.office() as office:
                self.assertEqual(read_edition(office, old['edition_id']), old)
                self.assertEqual(read_edition(office, new['edition_id']), new)
                self.assertEqual(catalog(office)['revision'], 3)
                self.assertEqual(office.ok('GET', '/materials/voice-a/v2')['summary'], '晚班复查。')

    def test_unknown_edition(self):
        with Workday() as day, day.office() as office:
            status, result = office.request('GET', '/editions/unissued')
            self.assertEqual((status, result['error']), (404, 'EDITION_NOT_FOUND'))
