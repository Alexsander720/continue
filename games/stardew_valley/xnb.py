"""Reads the .xnb files of the game: the container, its LZX compression (window of 64 KB) and the values inside.

    content = xnb.load(raw, CLASSES)

Works for text, numbers, lists, dictionaries and the plain data classes of the game, whose fields are given by the caller in
the order they are written. Textures, fonts, LZ4 and shared resources are not supported. Written from the description of the
format, not from the code of the game.
"""
import re
import struct

LIMIT = 32 * 1024 * 1024


class SaveFormatError(ValueError):
    pass


class Cursor:
    def __init__(self, raw):
        self.raw, self.pos = raw, 0

    def take(self, size):
        if size < 0 or self.pos + size > len(self.raw):
            raise SaveFormatError('truncated XNB')
        value = self.raw[self.pos:self.pos+size]
        self.pos += size
        return value

    def integer(self):
        return struct.unpack('<I', self.take(4))[0]

    def varint(self):
        value = 0
        for shift in range(0, 35, 7):
            byte = self.take(1)[0]
            value |= (byte & 127) << shift
            if byte < 128:
                if value > 2**31-1:
                    raise SaveFormatError('XNB varint overflow')
                return value
        raise SaveFormatError('invalid XNB varint')

    def string(self):
        size = self.varint()
        if size > 1024 * 1024:
            raise SaveFormatError('XNB string limit')
        return self.take(size).decode('utf8')


class Bits:
    """Little-endian 16-bit words, consumed most significant bit first."""
    def __init__(self, raw):
        self.input = Cursor(raw)
        self.word = self.left = 0

    def read(self, count):
        result = 0
        while count:
            if not self.left:
                self.word = struct.unpack('<H', self.input.take(2))[0]
                self.left = 16
            used = min(count, self.left)
            self.left -= used
            result = (result << used) | ((self.word >> self.left) & ((1 << used)-1))
            count -= used
        return result

    def align(self):
        if not self.left:
            self.input.take(2)
        self.word = self.left = 0


class Huffman:
    def __init__(self, lengths):
        self.codes, self.maximum = {}, max(lengths, default=0)
        if self.maximum > 16:
            raise SaveFormatError('Huffman length limit')
        counts = [lengths.count(i) for i in range(self.maximum+1)]
        next_code, code = {}, 0
        for width in range(1, self.maximum+1):
            code = (code + (counts[width-1] if width > 1 else 0)) << 1
            if code + counts[width] > 1 << width:
                raise SaveFormatError('oversubscribed Huffman tree')
            next_code[width] = code
        for symbol, width in enumerate(lengths):
            if width:
                self.codes[width, next_code[width]] = symbol
                next_code[width] += 1

    def symbol(self, bits):
        code = 0
        for width in range(1, self.maximum+1):
            code = (code << 1) | bits.read(1)
            found = self.codes.get((width, code))
            if found is not None:
                return found
        raise SaveFormatError('invalid Huffman symbol')


def read_lengths(bits, lengths, first, last):
    pretree = Huffman([bits.read(4) for _ in range(20)])
    index = first
    while index < last:
        code = pretree.symbol(bits)
        repeat = 1
        if code == 17:
            repeat, value = bits.read(4) + 4, 0
        elif code == 18:
            repeat, value = bits.read(5) + 20, 0
        elif code == 19:
            repeat = bits.read(1) + 4
            delta = pretree.symbol(bits)
            if delta > 16:
                raise SaveFormatError('invalid repeated code length')
            value = (lengths[index] - delta) % 17
        else:
            value = (lengths[index] - code) % 17
        if index + repeat > last:
            raise SaveFormatError('code length run overflow')
        lengths[index:index+repeat] = [value] * repeat
        index += repeat


class LZX16:
    def __init__(self):
        self.header = False
        self.history = bytearray()
        self.repeated = [1, 1, 1]
        self.kind = self.remaining = self.block_size = 0
        self.main_lengths, self.length_lengths = [0]*512, [0]*249
        self.main = self.length = self.aligned = None
        self.extra = [max(0, i//2-1) for i in range(32)]
        self.bases = []
        base = 0
        for count in self.extra:
            self.bases.append(base)
            base += 1 << count

    def frame(self, raw, size):
        bits = Bits(raw)
        if not self.header:
            if bits.read(1):
                raise SaveFormatError('Intel E8 LZX transform unsupported')
            self.header = True
        start = len(self.history)
        if not 0 < size <= 32768 or start + size > LIMIT:
            raise SaveFormatError('LZX output size limit')
        while len(self.history) - start < size:
            if not self.remaining:
                if self.kind == 3 and self.block_size & 1:
                    bits.input.take(1)
                self.kind = bits.read(3)
                self.remaining = self.block_size = (bits.read(16) << 8) | bits.read(8)
                if not self.remaining:
                    raise SaveFormatError('empty LZX block')
                if self.kind == 2:
                    self.aligned = Huffman([bits.read(3) for _ in range(8)])
                if self.kind in (1, 2):
                    read_lengths(bits, self.main_lengths, 0, 256)
                    read_lengths(bits, self.main_lengths, 256, 512)
                    self.main = Huffman(self.main_lengths)
                    read_lengths(bits, self.length_lengths, 0, 249)
                    self.length = Huffman(self.length_lengths)
                elif self.kind == 3:
                    bits.align()
                    self.repeated = list(struct.unpack('<3I', bits.input.take(12)))
                else:
                    raise SaveFormatError('invalid LZX block type')
            available = min(self.remaining, size-(len(self.history)-start))
            if self.kind == 3:
                self.history.extend(bits.input.take(available))
                self.remaining -= available
                continue
            while available:
                symbol = self.main.symbol(bits)
                if symbol < 256:
                    self.history.append(symbol)
                    available -= 1
                    self.remaining -= 1
                    continue
                symbol -= 256
                length = symbol & 7
                if length == 7:
                    length += self.length.symbol(bits)
                length += 2
                slot = symbol >> 3
                if slot < 3:
                    offset = self.repeated[slot]
                    if slot:
                        self.repeated[slot], self.repeated[0] = self.repeated[0], offset
                else:
                    extra = self.extra[slot]
                    offset = self.bases[slot] - 2
                    if self.kind == 2 and extra >= 3:
                        offset += (bits.read(extra-3) << 3) + self.aligned.symbol(bits)
                    elif extra:
                        offset += bits.read(extra)
                    else:
                        offset = 1
                    self.repeated = [offset, self.repeated[0], self.repeated[1]]
                if length > available or not 1 <= offset <= min(len(self.history), 65536):
                    raise SaveFormatError('invalid LZX match')
                for _ in range(length):
                    self.history.append(self.history[-offset])
                available -= length
                self.remaining -= length
        return bytes(self.history[start:])


def xnb_body(raw):
    if len(raw) > LIMIT or len(raw) < 10 or raw[:3] != b'XNB' or raw[4] != 5:
        raise SaveFormatError('unsupported XNB header')
    size = struct.unpack_from('<I', raw, 6)[0]
    if size != len(raw):
        raise SaveFormatError('XNB size mismatch')
    flags = raw[5]
    if flags & ~0x81:
        raise SaveFormatError('unsupported XNB flags/compression')
    if not flags & 0x80:
        return raw[10:]
    cursor = Cursor(raw[10:])
    output_size = cursor.integer()
    if not 0 < output_size <= LIMIT:
        raise SaveFormatError('XNB expansion limit')
    decoder = LZX16()
    output = bytearray()
    while len(output) < output_size:
        first, second = cursor.take(2)
        frame_size = 32768
        if first == 255:
            frame_size = (second << 8) | cursor.take(1)[0]
            block_size = int.from_bytes(cursor.take(2), 'big')
        else:
            block_size = (first << 8) | second
        if not 0 < frame_size <= 32768 or not block_size or len(output)+frame_size > output_size:
            raise SaveFormatError('invalid XNB frame size')
        output.extend(decoder.frame(cursor.take(block_size), frame_size))
    if cursor.raw[cursor.pos:] not in (b'', b'\x00'*5):
        raise SaveFormatError('trailing XNB frame bytes')
    return bytes(output)


class Values(Cursor):
    """The content part: a table of readers, then the root object. A reference is written as the number of its reader (0 = none),
    a value type is written without any mark."""

    NUMBERS = {"int": "i", "bool": "?", "float": "f", "double": "d", "Point": "2i", "Rectangle": "4i"}

    def __init__(self, raw, classes):
        super().__init__(xnb_body(raw))
        self.classes = classes
        count = self.varint()
        if not 1 <= count <= 64:
            raise SaveFormatError('XNB reader count')
        self.readers = []
        for _ in range(count):
            self.readers.append(self.string())
            self.integer()
        if self.varint() != 0:
            raise SaveFormatError('XNB shared resources unsupported')

    def number(self, kind):
        form = self.NUMBERS.get(kind, "i")   # everything else that is stored by value is an enumeration
        found = struct.unpack("<" + form, self.take(struct.calcsize("<" + form)))
        return found[0] if len(found) == 1 else list(found)

    def field(self, kind):
        """A field of a class: the type decides whether it is a value or a reference."""
        if kind.endswith("?"):
            return self.number(kind[:-1]) if self.number("bool") else None
        return self.reference() if kind == "object" else self.number(kind)

    def item(self, reader):
        """An element of a list or of a dictionary; `reader` is the name of its type."""
        kinds = {"Int32": "int", "Boolean": "bool", "Single": "float"}
        name = reader.split(",")[0].split(".")[-1]
        return self.number(kinds[name]) if name in kinds else self.reference()

    def many(self):
        size = self.integer()
        if size > 100_000:
            raise SaveFormatError('XNB entry limit')
        return range(size)

    def reference(self):
        index = self.varint()
        if index == 0:
            return None
        if index > len(self.readers):
            raise SaveFormatError('unknown XNB reader')
        reader = self.readers[index - 1]
        name = re.match(r"[\w.]+", reader).group().split(".")[-1]
        inner = re.findall(r"\[([^\[\]]+)\]", reader.replace("[]", "()"))
        if name == "StringReader":
            return self.string()
        if name in ("ListReader", "ArrayReader"):
            return [self.item(inner[0]) for _ in self.many()]
        if name == "DictionaryReader":
            result = {}
            for _ in self.many():
                key = self.item(inner[0])
                if key in result:
                    raise SaveFormatError('duplicate XNB key')
                result[key] = self.item(inner[1])
            return result
        if name == "ReflectiveReader":
            return self.structure(inner[0].split(",")[0].split(".")[-1])
        raise SaveFormatError('unsupported XNB reader: ' + reader[:80])

    def structure(self, name):
        parent, fields = self.classes[name]
        result = self.structure(parent) if parent else {}
        for field, kind in fields:
            result[field] = self.field(kind)
        return result


def load(raw, classes=()):
    values = Values(raw, classes or {})
    result = values.reference()
    if values.pos != len(values.raw):
        raise SaveFormatError('trailing XNB content bytes')
    return result
