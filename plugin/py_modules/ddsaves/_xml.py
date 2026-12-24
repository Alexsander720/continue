"""A small XML tree over pyexpat: the Python of the Steam Deck has no xml.* modules.

    root = parse(raw, "SaveData")
    root.child("Areas").all("AreaStats")      # a missing part reads as an empty element
    root.number("Time"), root.child("Name").text, node.attributes

Declarations and entities are refused, so are files that are too deep or have too many elements.
"""
from ddsaves._engines import SaveFormatError


class Node:
    __slots__ = ("tag", "attributes", "children", "text")

    def __init__(self, tag, attributes=None):
        self.tag, self.attributes, self.children, self.text = tag, attributes or {}, [], ""

    def all(self, name):
        return [child for child in self.children if child.tag == name]

    def child(self, *names):
        """The only child of that name, or an empty one, so that a missing part reads as "nothing yet"."""
        node = self
        for name in names:
            found = node.all(name)
            if len(found) > 1:
                raise SaveFormatError("duplicate field")
            node = found[0] if found else Node(name)
        return node

    def number(self, name, needed=False):
        """A whole number that is not negative; a missing or empty one is 0 unless it is needed."""
        node = self.child(name)
        text = node.text.strip()
        if not text and not needed and not node.children:
            return 0
        if node.children or not (text.isascii() and text.isdigit() and len(text) <= 19 and int(text) < 2 ** 63):
            raise SaveFormatError("not a number")
        return int(text)

    def yes(self, name):
        return self.attributes.get(name) == "true"


def parse(raw, root, max_nodes=100_000):
    import pyexpat
    parser = pyexpat.ParserCreate()
    top = Node("")
    stack, count = [top], 0

    def refuse(*_):
        raise SaveFormatError("XML declaration forbidden")

    def start(tag, attributes):
        nonlocal count
        count += 1
        if count > max_nodes or len(stack) > 64 or len(attributes) > 128:
            raise SaveFormatError("XML complexity bound")
        node = Node(tag, attributes)
        stack[-1].children.append(node)
        stack.append(node)

    def text(value):
        stack[-1].text += value

    parser.buffer_text = True
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = refuse
    try:
        parser.Parse(raw, True)
    except pyexpat.ExpatError as exc:
        raise SaveFormatError("invalid XML") from exc
    if [node.tag for node in top.children] != [root]:
        raise SaveFormatError("unexpected XML root")
    return top.children[0]
