import json

from tests.support import Workday, catalog, choice, confirm, give_back, order_data, publish, read_edition, receive


def run_workday():
    first_request = order_data('room-a', 'east', 'A', ['B', 'C'])
    second_request = order_data('room-b', 'west', 'B', ['A', 'C'])
    publish_request = {'book_id': 'river', 'request_id': 'afternoon'}
    with Workday() as day:
        with day.office() as office:
            morning_catalog = office.ok('POST', '/sample', {})
            morning = publish(office, 'morning')
            first = office.ok('POST', '/orders', first_request)
            second = office.ok('POST', '/orders', second_request)
        with day.desk('east') as east, day.desk('west') as west:
            proof_a = receive(east, first)['proof']
            proof_b = receive(west, second)['proof']
            assert proof_a['reading_order'] == ['A', 'B', 'C'], proof_a
            assert proof_b['approved'] == ['C'], proof_b
            refused_status, refused = west.request('POST', '/confirmations', choice(second, 'A'))
            assert (refused_status, refused.get('error')) == (400, 'UNPERMITTED_CHOICE'), refused
            assert day.saved_receipt('west', second['order_id']) is None
            b_receipt = confirm(west, second, 'C')
            lost_status, lost_body = east.request('POST', '/confirmations', choice(first, 'B'), discard_body=True)
            assert (lost_status, lost_body) == (200, None)
        original = day.saved_receipt('east', first['order_id'])
        with day.desk('east') as east:
            a_receipt = confirm(east, first, 'B')
            assert a_receipt == original and a_receipt['parent_id'] == 'B', a_receipt
            changed_status, changed = east.request('POST', '/confirmations', choice(first, 'C'))
            assert (changed_status, changed.get('error')) == (409, 'CHOICE_CONFLICT'), changed
        with day.office() as office:
            assert catalog(office) == morning_catalog
            b_return = give_back(office, second, b_receipt)
            middle = catalog(office)
            blocked_status, blocked = office.request('POST', '/editions', publish_request)
            assert (blocked_status, blocked.get('error')) == (409, 'PENDING_RETURNS'), blocked
            assert 'edition_id' not in blocked and blocked['pending_order_ids'] == ['work:room-a'], blocked
            assert read_edition(office, morning['edition_id']) == morning
            assert office.ok('POST', '/orders', first_request) == first
            a_return = give_back(office, first, a_receipt)
            final = catalog(office)
            assert give_back(office, second, b_receipt) == b_return
            assert catalog(office) == final
            afternoon = office.ok('POST', '/editions', publish_request)
            assert read_edition(office, afternoon['edition_id']) == afternoon
            assert read_edition(office, morning['edition_id']) == morning

    expected = {
        'first_approved': ['B', 'C'], 'second_approved': ['C'],
        'rejected_parent': 'UNPERMITTED_CHOICE', 'confirmed_parents': ['B', 'C'],
        'prefix_parents': {'A': 'R', 'B': 'C', 'C': 'R'},
        'prefix_reading_order': ['A', 'C', 'B'],
        'final_parents': {'A': 'B', 'B': 'C', 'C': 'R'},
        'final_reading_order': ['C', 'B', 'A'], 'return_revisions': [2, 3],
    }
    actual = {
        'first_approved': first['approved'], 'second_approved': second['approved'],
        'rejected_parent': refused['error'], 'confirmed_parents': [a_receipt['parent_id'], b_receipt['parent_id']],
        'prefix_parents': dict(middle['edges']), 'prefix_reading_order': middle['reading_order'],
        'final_parents': dict(final['edges']), 'final_reading_order': final['reading_order'],
        'return_revisions': [b_return['revision'], a_return['revision']],
    }
    downstream_expected = {
        'old_edition': 'edition:morning', 'old_reading_order': ['A', 'B', 'C'],
        'new_edition': 'edition:afternoon', 'new_reading_order': ['C', 'B', 'A'],
        'material_versions': [['voice-c', 'v1'], ['voice-b', 'v1'], ['voice-a', 'v1']],
        'sources': [['work:room-a', 'confirmation:work:room-a', 'B', 3],
                    ['work:room-b', 'confirmation:work:room-b', 'C', 2]],
    }
    downstream_actual = {
        'old_edition': morning['edition_id'], 'old_reading_order': morning['reading_order'],
        'new_edition': afternoon['edition_id'], 'new_reading_order': afternoon['reading_order'],
        'material_versions': [[entry['excerpt']['material_id'], entry['excerpt']['version']]
                              for entry in afternoon['entries']],
        'sources': [[source['order_id'], source['confirmation_id'], source['parent_id'], source['returned_revision']]
                    for source in afternoon['sources']],
    }
    assert actual == expected, actual
    assert downstream_actual == downstream_expected, downstream_actual
    return {
        'case_id': 'V6',
        'input': {'initial_edges': morning_catalog['edges'], 'requests': [first_request, second_request],
                  'return_order': [second['order_id'], first['order_id']]},
        'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': ['catalog/trees.py', 'catalog/moves.py', 'dispatch/eligibility.py',
                       'desk/choices.py', 'dispatch/returns.py', 'release/readiness.py',
                       'release/contents.py', 'release/provenance.py'],
        'oracle': '手算父边和先序。乙移入 A 会与甲移入 B 形成两章环。乙移入 C 后先归，目录为 R 下 A、C 及 C 下 B。甲再移入 B，读序为 C、B、A。发布出处按签发顺序保留，各记录实际交回修订。',
    }


if __name__ == '__main__':
    print('POINTWISE_SCENARIO ' + json.dumps(run_workday(), ensure_ascii=False, sort_keys=True))
