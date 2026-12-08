import unittest

from tests.support import Workday, catalog, confirm, give_back, new_book, order_data, receive


class CatalogTests(unittest.TestCase):
    def test_import_and_order(self):
        with Workday() as day, day.office() as office:
            initial = office.ok('POST', '/sample', {})
            self.assertEqual(initial['revision'], 1)
            self.assertEqual(initial['reading_order'], ['A', 'B', 'C'])
            self.assertEqual(initial['edges'], [['A', 'R'], ['B', 'R'], ['C', 'R']])
            by_id = {chapter['chapter_id']: chapter for chapter in initial['chapters']}
            self.assertEqual(by_id['A']['material'], {'material_id': 'voice-a', 'version': 'v1'})
            self.assertEqual(initial, catalog(office))
            self.assertEqual(initial, office.ok('POST', '/sample', {}))

    def test_material_replay(self):
        material = {'material_id': 'witness', 'version': 'v1', 'name': '采访原题', 'summary': '  原摘要\n'}
        with Workday() as day, day.office() as office:
            self.assertEqual(office.ok('POST', '/materials', material), material)
            self.assertEqual(office.ok('POST', '/materials', material), material)
            for invalid in (material | {'summary': ' \n'}, material | {'name': '改名'},
                            material | {'version': 'v2', 'summary': '\t'}):
                status, result = office.request('POST', '/materials', invalid)
                self.assertEqual((status, result['error']), (400, 'INVALID_MATERIAL'))
            self.assertEqual(office.ok('GET', '/materials/witness/v1'), material)
            self.assertEqual(office.request('GET', '/materials/witness/v2')[0], 404)

    def test_ordered_tree(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            request = new_book('ordered', [('B', 'R'), ('A', 'R'), ('D', 'B')])
            saved = office.ok('POST', '/catalogs', request)
            self.assertEqual(saved['reading_order'], ['B', 'D', 'A'])
            self.assertEqual(saved['edges'], [['B', 'R'], ['A', 'R'], ['D', 'B']])
            self.assertEqual(catalog(office, 'ordered'), saved)

    def test_resume_catalog(self):
        with Workday() as day:
            with day.office() as office:
                office.ok('POST', '/sample', {})
                permit = office.ok('POST', '/orders', order_data('resume', 'east', 'A', ['B']))
            with day.desk('east') as desk:
                receive(desk, permit)
                receipt = confirm(desk, permit, 'B')
            with day.office() as office:
                give_back(office, permit, receipt)
                saved = catalog(office)
                self.assertEqual(saved['revision'], 2)
                self.assertEqual(saved['reading_order'], ['B', 'A', 'C'])
                self.assertEqual(dict(saved['edges'])['A'], 'B')
            with day.office() as office:
                self.assertEqual(office.ok('POST', '/sample', {}), saved)
                self.assertEqual(catalog(office), saved)

    def test_missing_material(self):
        with Workday() as day, day.office() as office:
            request = new_book('missing', [('A', 'R')])
            status, result = office.request('POST', '/catalogs', request)
            self.assertEqual((status, result['error']), (400, 'MISSING_MATERIAL_VERSION'))
            self.assertEqual(office.request('GET', '/catalogs/missing')[0], 404)
            status, result = office.request('POST', '/orders', order_data('missing', 'east', 'A', ['R'], 'missing'))
            self.assertEqual((status, result['error']), (404, 'CATALOG_NOT_FOUND'))

    def test_exact_version(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            request = new_book('missing-version', [('A', 'R')])
            request['chapters'][1]['material']['version'] = 'v2'
            status, result = office.request('POST', '/catalogs', request)
            self.assertEqual((status, result['error']), (400, 'MISSING_MATERIAL_VERSION'))
            self.assertEqual((result['material_id'], result['version']), ('voice-a', 'v2'))
            self.assertEqual(office.request('GET', '/catalogs/missing-version')[0], 404)
            self.assertEqual(catalog(office)['revision'], 1)

    def test_invalid_tree(self):
        with Workday() as day, day.office() as office:
            office.ok('POST', '/sample', {})
            duplicate = new_book('duplicate', [('A', 'R')])
            duplicate['chapters'].append(duplicate['chapters'][1])
            disconnected = new_book('disconnected', [('A', 'R'), ('B', 'A')])
            disconnected['edges'].pop()
            unknown_parent = new_book('unknown-parent', [('A', 'unlisted')])
            cycle = new_book('cycle', [('A', 'B'), ('B', 'A')])
            for request, error in ((duplicate, 'INVALID_CHAPTER'), (disconnected, 'INVALID_TREE'),
                                   (unknown_parent, 'INVALID_TREE'), (cycle, 'INVALID_TREE')):
                with self.subTest(book=request['book_id']):
                    status, result = office.request('POST', '/catalogs', request)
                    self.assertEqual((status, result['error']), (400, error))
                    self.assertEqual(office.request('GET', '/catalogs/' + request['book_id'])[0], 404)
