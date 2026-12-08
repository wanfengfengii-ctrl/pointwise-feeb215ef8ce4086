from dataclasses import dataclass

from service import Problem, array, text


class InvalidTree(Problem):
    code = 'INVALID_TREE'


@dataclass(frozen=True)
class ChapterTree:
    root: str
    edges: tuple[tuple[str, str], ...]

    @classmethod
    def from_document(cls, root, edges):
        ordered_edges = []
        for edge in array(edges, 'edges'):
            if not isinstance(edge, list) or len(edge) != 2:
                raise InvalidTree('Each edge must be [child, parent]')
            child, parent = edge
            ordered_edges.append((text(child, 'child'), text(parent, 'parent')))
        tree = cls(text(root, 'root'), tuple(ordered_edges))
        validate_tree(tree)
        return tree

    def document(self):
        return {'root': self.root, 'edges': [list(edge) for edge in self.edges]}


def _children(tree):
    children = {}
    for child, parent in tree.edges:
        children.setdefault(parent, []).append(child)
    return children


def reading_order(tree):
    children = _children(tree)
    stack = list(reversed(children.get(tree.root, ())))
    order = []
    while stack:
        chapter = stack.pop()
        order.append(chapter)
        stack.extend(reversed(children.get(chapter, ())))
    return tuple(order)


def validate_tree(tree, chapter_ids=None):
    nodes = {tree.root}
    for child, _ in tree.edges:
        if child in nodes:
            raise InvalidTree('The root has no parent and each other chapter has just one')
        nodes.add(child)
    if chapter_ids is not None and nodes != set(chapter_ids):
        raise InvalidTree('The edges must cover exactly the supplied non-root chapters')
    if any(parent not in nodes for _, parent in tree.edges):
        raise InvalidTree('Every parent must be a chapter of this book')
    if len(reading_order(tree)) != len(nodes) - 1:
        raise InvalidTree('All chapters must be reachable from the root without a cycle')
