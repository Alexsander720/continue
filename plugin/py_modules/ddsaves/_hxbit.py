"""hxbit: the way games made with Heaps write their objects down. First every class is described, then come the values.

The descriptions lie in the save itself, so each field is found by its own name. Only dictionaries, lists and plain values are
made here, and everything that can grow has a limit. The format is public: https://github.com/HeapsIO/hxbit.
"""
from __future__ import annotations

import struct

from ddsaves._engines import SaveFormatError

(INT, FLOAT, BOOL, TEXT, BYTES, OBJECT, ENUM, MAP, ARRAY, FIELDS, ALIAS, VECTOR, NULL, UNKNOWN, DYNAMIC, INT64, FLAGS,
 STRUCT) = range(1, 19)
PLAIN = (INT, FLOAT, BOOL)      # these are never null, so a set of fields has no mark for them
MAX_STEPS = 500_000
MAX_DEPTH = 64
MAX_ITEMS = 100_000


class _Enough(Exception):
    """Raised with the object that was looked for."""


class Reader:
    def __init__(self, data: bytes):
        self.data, self.at, self.steps = data, 0, 0
        self.classes, self.numbers, self.known, self.last = {}, {}, {}, None
        self._head()

    # --- the smallest parts
    def take(self, size):
        if not 0 <= size <= len(self.data) - self.at:
            raise SaveFormatError("hxbit: the data ends too early")
        self.at += size
        return self.data[self.at - size:self.at]

    def byte(self):
        return self.take(1)[0]

    def integer(self):
        value = self.byte()
        return struct.unpack("<i", self.take(4))[0] if value == 0x80 else value

    def flag(self):
        value = self.byte()
        if value > 1:
            raise SaveFormatError("hxbit: not a yes or no")
        return value == 1

    def size(self, limit=MAX_ITEMS):
        """How much follows, or None: the format writes one more than there is, and 0 for nothing at all."""
        value = self.integer() - 1
        if not -1 <= value <= limit:
            raise SaveFormatError("hxbit: too long")
        return None if value < 0 else value

    def text(self):
        size = self.size(65_536)
        return None if size is None else self.take(size).decode("utf-8")

    def step(self, depth):
        self.steps += 1
        if depth > MAX_DEPTH or self.steps > MAX_STEPS:
            raise SaveFormatError("hxbit: too complex")

    # --- the classes
    def _head(self):
        if self.text() != "HXS" or self.byte() != 1:
            raise SaveFormatError("hxbit: another version")
        names = []
        while (name := self.text()) is not None:
            if name in names or len(names) >= 512:
                raise SaveFormatError("hxbit: bad list of classes")
            names.append(name)
            self.numbers[struct.unpack(">H", self.take(2))[0]] = name
            self.take(4)
        size = self.integer()
        end = self.at + size
        for name in names:
            if not self.integer():
                raise SaveFormatError("hxbit: a class without a description")
            final = self.flag()
            fields = [self.text() for _ in range(self.size() or 0)]
            kinds = [self.kind() for _ in range(self.size() or 0)]
            if len(fields) != len(kinds):
                raise SaveFormatError("hxbit: fields without a type")
            self.classes[name] = final, list(zip(fields, kinds))
        if self.at != end:
            raise SaveFormatError("hxbit: bad descriptions")

    def kind(self, depth=0):
        self.step(depth)
        tag = self.byte()
        if tag in (INT, FLOAT, BOOL, TEXT, BYTES, INT64, UNKNOWN, DYNAMIC, STRUCT):
            return (tag,)
        if tag in (OBJECT, ENUM):
            return tag, self.text()
        if tag == MAP:
            return tag, self.kind(depth + 1), self.kind(depth + 1)
        if tag in (ARRAY, ALIAS, VECTOR, NULL, FLAGS):
            return tag, self.kind(depth + 1)
        if tag == FIELDS:
            fields = []
            for _ in range(self.size() or 0):
                if self.byte() != 4:        # name, may be absent, type
                    raise SaveFormatError("hxbit: unknown description")
                fields.append((self.text(), self.flag(), self.kind(depth + 1)))
            return tag, fields
        raise SaveFormatError("hxbit: unknown type")

    # --- the values
    def object(self, name, depth=0):
        """The next object: `name` is the class it was written as. One that was met before is only named by its number."""
        self.step(depth)
        number = self.integer()
        if not number or number in self.known:
            return self.known.get(number)
        if not self.classes[name][0]:       # the class has heirs: the real one follows
            name = self.numbers[struct.unpack(">H", self.take(2))[0]]
        value = self.known[number] = {}
        for field, kind in self.classes[name][1]:
            value[field] = self.value(kind, depth + 1)
            if self.last == (name, field):
                raise _Enough(value)
        return value

    def part(self, root, name, *fields):
        """The first object of the class `name` inside the next `root`, read as far as the last of `fields` it has.

        What stands behind them is never looked at, so it may be anything. Nothing can be read after this.
        """
        have = [field for field, _ in self.classes[name][1] if field in fields]
        self.last = name, have[-1] if have else None
        try:
            self.object(root)
        except _Enough as found:
            return found.args[0]
        raise SaveFormatError("hxbit: no such object")

    def value(self, kind, depth=0):
        self.step(depth)
        tag = kind[0]
        if tag in (INT, FLAGS):
            return self.integer()
        if tag == FLOAT:
            return struct.unpack("<f", self.take(4))[0]
        if tag == BOOL:
            return self.flag()
        if tag == TEXT:
            return self.text()
        if tag == INT64:
            return struct.unpack("<q", self.take(8))[0]
        if tag == OBJECT:
            return self.object(kind[1], depth + 1)
        if tag == ENUM:                     # its number; values that carry something more are not supported
            return self.byte()
        if tag == ALIAS:
            return self.value(kind[1], depth + 1)
        if tag == NULL:
            return self.value(kind[1], depth + 1) if self.flag() else None
        if tag == FIELDS:
            marks = self.integer()
            if not marks:
                return None
            marks, found = marks - 1, {}
            for name, _, inner in kind[1]:
                while inner[0] == ALIAS:
                    inner = inner[1]
                if inner[0] not in PLAIN:
                    marks, here = marks >> 1, marks & 1
                    if not here:
                        continue
                found[name] = self.value(inner, depth + 1)
            return found
        if tag not in (BYTES, MAP, ARRAY, VECTOR):
            raise SaveFormatError("hxbit: a value of an unknown type")
        size = self.size()
        if size is None:
            return None
        if tag == BYTES:
            return self.take(size)
        if tag == MAP:
            return [(self.value(kind[1], depth + 1), self.value(kind[2], depth + 1)) for _ in range(size)]
        return [self.value(kind[1], depth + 1) for _ in range(size)]

    def end(self):
        if self.at != len(self.data):
            raise SaveFormatError("hxbit: something is left over")
