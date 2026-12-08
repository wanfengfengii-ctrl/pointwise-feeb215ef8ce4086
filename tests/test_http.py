import unittest
from concurrent.futures import ThreadPoolExecutor

from demo import run_workday
from tests.support import Workday, catalog, order_data


class HttpTests(unittest.TestCase):
    def test_sample_workday(self):
        evidence = run_workday()
        self.assertEqual(evidence['actual'], evidence['expected'])
        self.assertEqual(evidence['downstream_actual'], evidence['downstream_expected'])

    def test_concurrent_issue_sees_outstanding_commitment(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            requests = [order_data('east', 'east', 'A', ['B']), order_data('west', 'west', 'B', ['A'])]
            with ThreadPoolExecutor(max_workers=2) as workers:
                futures = [workers.submit(office.request, 'POST', '/orders', request) for request in requests]
                results = [future.result() for future in futures]
            self.assertEqual(sorted(status for status, _ in results), [200, 409])
            winner = next(result for status, result in results if status == 200)
            failure = next(result for status, result in results if status == 409)
            self.assertEqual(failure['error'], 'NO_COMPATIBLE_OPTIONS')
            status, pending = office.request('POST', '/editions', {'book_id': 'river', 'request_id': 'now'})
            self.assertEqual((status, pending['error']), (409, 'PENDING_RETURNS'))
            self.assertEqual(pending['pending_order_ids'], [winner['order_id']])
            self.assertEqual(catalog(office)['reading_order'], ['A', 'B', 'C'])
