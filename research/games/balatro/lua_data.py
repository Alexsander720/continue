"""Non-executing Lua literal subset used by Balatro's STR_PACK and localization.

No eval/loadstring, calls, functions, metatables, concatenation or arithmetic.
All tables become dictionaries (numeric array keys remain 1-based).
"""
import math
import re
import zlib
from ddsaves._engines import SaveFormatError
from safe_data import LIMIT

NUMBER = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
IDENT = re.compile(r'[A-Za-z_][A-Za-z_0-9]*')
LONG = re.compile(r'\[(=*)\[')


class LuaParser:
    def __init__(self, text):
        self.text, self.pos, self.nodes = text, 0, 0

    def whitespace(self):
        while self.pos < len(self.text):
            if self.text[self.pos].isspace():
                self.pos += 1
            elif self.text.startswith('--', self.pos):
                self.pos += 2
                match = LONG.match(self.text, self.pos)
                if match:
                    self.long_string(match)
                else:
                    end = self.text.find('\n', self.pos)
                    self.pos = len(self.text) if end < 0 else end + 1
            else:
                break

    def take(self, value):
        self.whitespace()
        if not self.text.startswith(value, self.pos):
            raise SaveFormatError('unexpected Lua token')
        self.pos += len(value)

    def long_string(self, match):
        start = match.end()
        end_token = ']' + match.group(1) + ']'
        end = self.text.find(end_token, start)
        if end < 0:
            raise SaveFormatError('unterminated Lua block')
        self.pos = end + len(end_token)
        value = self.text[start:end]
        if value.startswith('\r\n'):
            value = value[2:]
        elif value.startswith('\n'):
            value = value[1:]
        return value

    def string(self):
        quote = self.text[self.pos]
        self.pos += 1
        chars = []
        escapes = {'a': '\a', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r',
                   't': '\t', 'v': '\v', '\\': '\\', '"': '"', "'": "'"}
        while self.pos < len(self.text):
            char = self.text[self.pos]
            self.pos += 1
            if char == quote:
                return ''.join(chars)
            if char in '\r\n':
                raise SaveFormatError('unescaped Lua newline')
            if char == '\\':
                if self.pos >= len(self.text):
                    raise SaveFormatError('truncated Lua escape')
                char = self.text[self.pos]
                self.pos += 1
                if char.isascii() and char.isdigit():
                    digits = char
                    while len(digits) < 3 and self.pos < len(self.text) and self.text[self.pos] in '0123456789':
                        digits += self.text[self.pos]
                        self.pos += 1
                    if int(digits) > 255:
                        raise SaveFormatError('Lua byte escape out of range')
                    chars.append(chr(int(digits)))
                elif char in escapes:
                    chars.append(escapes[char])
                elif char == '\n':
                    chars.append('\n')
                elif char == '\r':
                    if self.text.startswith('\n', self.pos):
                        self.pos += 1
                    chars.append('\n')
                else:
                    raise SaveFormatError('unsupported Lua escape')
            else:
                chars.append(char)
        raise SaveFormatError('unterminated Lua string')

    def value(self, depth=0):
        self.nodes += 1
        if depth > 64 or self.nodes > 100_000:
            raise SaveFormatError('Lua complexity limit')
        self.whitespace()
        if self.pos >= len(self.text):
            raise SaveFormatError('truncated Lua value')
        char = self.text[self.pos]
        if char == '{':
            self.pos += 1
            result, array_index = {}, 1
            while True:
                self.whitespace()
                if self.pos >= len(self.text):
                    raise SaveFormatError('truncated Lua table')
                if self.text[self.pos] == '}':
                    self.pos += 1
                    return result
                key = None
                match = IDENT.match(self.text, self.pos)
                if char_at(self.text, self.pos) == '[' and not LONG.match(self.text, self.pos):
                    self.pos += 1
                    key = self.value(depth + 1)
                    if type(key) not in (str, int):
                        raise SaveFormatError('unsupported Lua key')
                    self.take(']')
                    self.take('=')
                elif match:
                    saved = self.pos
                    self.pos = match.end()
                    self.whitespace()
                    if char_at(self.text, self.pos) == '=':
                        key = match.group()
                        self.pos += 1
                    else:
                        self.pos = saved
                if key is None:
                    key = array_index
                    array_index += 1
                item = self.value(depth + 1)
                if key in result:
                    raise SaveFormatError('duplicate Lua key')
                result[key] = item
                self.whitespace()
                if char_at(self.text, self.pos) in (',', ';'):
                    self.pos += 1
                elif char_at(self.text, self.pos) != '}':
                    raise SaveFormatError('expected Lua separator')
        if char in ('"', "'"):
            return self.string()
        match = LONG.match(self.text, self.pos)
        if match:
            return self.long_string(match)
        match = NUMBER.match(self.text, self.pos)
        if match:
            self.pos = match.end()
            token = match.group()
            if len(token) > 128:
                raise SaveFormatError('Lua number size')
            result = float(token) if any(c in token for c in '.eE') else int(token)
            if isinstance(result, float) and not math.isfinite(result):
                raise SaveFormatError('nonfinite Lua number')
            return result
        match = IDENT.match(self.text, self.pos)
        if match and match.group() in ('true', 'false', 'nil'):
            self.pos = match.end()
            return {'true': True, 'false': False, 'nil': None}[match.group()]
        raise SaveFormatError('Lua executable or unsupported syntax')


def char_at(text, index):
    return text[index:index+1]


def parse_lua(raw):
    if len(raw) > LIMIT:
        raise SaveFormatError('Lua size limit')
    text = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
    if len(text.encode('utf-8')) > LIMIT:
        raise SaveFormatError('Lua size limit')
    parser = LuaParser(text)
    parser.take('return')
    # Require an actual keyword, not an identifier prefix.
    if char_at(text, parser.pos) and (char_at(text, parser.pos).isalnum() or char_at(text, parser.pos) == '_'):
        raise SaveFormatError('invalid return keyword')
    result = parser.value()
    parser.whitespace()
    if parser.pos != len(text) or not isinstance(result, dict):
        raise SaveFormatError('trailing Lua syntax or non-table root')
    return result


def decode_jkr(raw):
    if len(raw) > LIMIT:
        raise SaveFormatError('compressed size limit')
    if raw.startswith(b'return'):
        return parse_lua(raw)  # Legacy plain format explicitly accepted by game code.
    decoder = zlib.decompressobj(-15)
    try:
        decoded = decoder.decompress(raw, LIMIT + 1)
    except zlib.error as exc:
        raise SaveFormatError('invalid raw deflate') from exc
    if len(decoded) > LIMIT or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
        raise SaveFormatError('oversized, incomplete or trailing deflate stream')
    return parse_lua(decoded)
