"""AES decryption for saves whose key is stored in the game's own files. Standard library only.

A save has thousands of blocks of 16 bytes and every block goes through the same steps, so all blocks are done at once:
byte 0 of every block is one string, byte 1 the next one. A table lookup is then `bytes.translate`, an exclusive or is
one operation on two large numbers. A save of 400 KB takes a few hundredths of a second on any computer, and there is no
need for a crypto package or for the openssl program.
"""
from __future__ import annotations

from functools import lru_cache

MIX = (14, 11, 13, 9)   # the inverse mixing step: a byte is made of the four bytes of its column, times these numbers
# Where those four bytes were before the rows were shifted.
SOURCES = [[4 * ((at // 4 - (at + step) % 4) % 4) + (at + step) % 4 for step in range(4)] for at in range(16)]


def _times(a: int, b: int) -> int:
    """The product of two bytes in the field of AES."""
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = (a << 1) ^ (0x11B if a & 0x80 else 0)
        b >>= 1
    return result


@lru_cache(maxsize=None)
def _tables():
    """The S-box, the way back through it, the products with MIX, and the last two in one lookup."""
    powers = [1]                                        # the powers of 3 are all the bytes except zero
    while len(powers) < 255:
        powers.append(_times(powers[-1], 3))
    inverse = {power: powers[-at % 255] for at, power in enumerate(powers)}
    box = bytearray()
    for x in range(256):
        bits = inverse.get(x, 0)
        bits ^= bits << 1 ^ bits << 2 ^ bits << 3 ^ bits << 4
        box.append((bits ^ bits >> 8) & 0xFF ^ 0x63)
    back = bytearray(256)
    for x, y in enumerate(box):
        back[y] = x
    products = [bytes(_times(x, number) for x in range(256)) for number in MIX]
    return bytes(box), bytes(back), products, [bytes(back).translate(table) for table in products]


def _round_keys(key: bytes) -> list:
    box = _tables()[0]
    words = [key[at:at + 4] for at in range(0, len(key), 4)]
    size, constant = len(words), 1
    while len(words) < 4 * (size + 7):
        word = words[-1]
        if len(words) % size == 0:
            word = (word[1:] + word[:1]).translate(box)
            word = bytes([word[0] ^ constant]) + word[1:]
            constant = _times(constant, 2)
        elif size > 6 and len(words) % size == 4:
            word = word.translate(box)
        words.append(bytes(a ^ b for a, b in zip(words[-size], word)))
    return [b"".join(words[at:at + 4]) for at in range(0, len(words), 4)]


def ecb_decrypt(key: bytes, data: bytes) -> bytes:
    """Whole blocks, a key of 16, 24 or 32 bytes. The padding stays."""
    if len(key) not in (16, 24, 32) or not data or len(data) % 16:
        raise ValueError("AES: size of the key or of the data")
    _, back, products, mixed = _tables()
    first, *middle, last = _round_keys(bytes(key))
    count = len(data) // 16
    ones = int.from_bytes(b"\1" * count, "little")      # times a byte: this byte once for every block

    def column(number: int) -> bytes:
        return number.to_bytes(count, "little")

    state = [column(int.from_bytes(data[at::16], "little") ^ ones * last[at]) for at in range(16)]
    for round_key in reversed(middle):
        after = []
        for at, sources in enumerate(SOURCES):
            number = 0
            for step, source in enumerate(sources):
                number ^= int.from_bytes(state[source].translate(mixed[step]), "little")
                number ^= ones * products[step][round_key[at // 4 * 4 + (at + step) % 4]]
            after.append(column(number))
        state = after
    result = bytearray(len(data))
    for at, sources in enumerate(SOURCES):
        result[at::16] = column(int.from_bytes(state[sources[0]].translate(back), "little") ^ ones * first[at])
    return bytes(result)


def cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    """The same for the chained mode: every block is also mixed with the encrypted block before it."""
    if len(iv) != 16:
        raise ValueError("AES: size of the first block")
    plain = int.from_bytes(ecb_decrypt(key, data), "little") ^ int.from_bytes(iv + data[:-16], "little")
    return plain.to_bytes(len(data), "little")


def unpad(data: bytes) -> bytes:
    """Take off PKCS #7 padding. Without it the key was wrong or the file is damaged."""
    size = data[-1] if data else 0
    if not 1 <= size <= 16 or data[-size:] != bytes([size]) * size:
        raise ValueError("AES: broken padding")
    return data[:-size]
