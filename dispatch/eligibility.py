from catalog.moves import apply_move
from catalog.trees import InvalidTree


def _acyclic(parent_options):
    incoming = dict.fromkeys(parent_options, 0)
    for parents in parent_options.values():
        for parent in parents:
            incoming[parent] += 1

    remaining = [chapter for chapter, count in incoming.items() if count == 0]
    visited = 0
    while remaining:
        chapter = remaining.pop()
        visited += 1
        for parent in parent_options[chapter]:
            incoming[parent] -= 1
            if incoming[parent] == 0:
                remaining.append(parent)
    return visited == len(parent_options)


def compatible_parents(tree, chapter_id, candidates, pending):
    options = {child: {parent} for child, parent in tree.edges}
    options[tree.root] = set()
    for permit in pending:
        options[permit.chapter_id].update(permit.approved)

    approved = []
    for parent in dict.fromkeys(candidates):
        try:
            apply_move(tree, chapter_id, parent)
        except InvalidTree:
            continue

        # A simple cycle uses at most one parent per chapter. Its edges could
        # therefore be realized together by a prefix of the outstanding moves.
        original = options[chapter_id]
        options[chapter_id] = original | {parent}
        if _acyclic(options):
            approved.append(parent)
        options[chapter_id] = original
    return tuple(approved)
