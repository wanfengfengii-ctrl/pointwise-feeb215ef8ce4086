from catalog.trees import ChapterTree, InvalidTree, validate_tree


def apply_move(tree, chapter_id, parent_id):
    parents = dict(tree.edges)
    if chapter_id not in parents:
        raise InvalidTree('The moved chapter must exist and cannot be the root')
    if parent_id != tree.root and parent_id not in parents:
        raise InvalidTree('The destination parent does not exist')

    remaining = tuple(edge for edge in tree.edges if edge[0] != chapter_id)
    moved = ChapterTree(tree.root, remaining + ((chapter_id, parent_id),))
    validate_tree(moved)
    return moved
