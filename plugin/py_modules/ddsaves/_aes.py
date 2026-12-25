"""AES decryption for saves whose key is stored in the game's own files. Standard library only.

A save has thousands of blocks of 16 bytes and every block goes through the same steps, so all blocks are done at once:
byte 0 of every block is one large number, byte 1 the next one. A table lookup is then `bytes.translate`, an exclusive or
and a multiplication by two are a few operations on large numbers. A save of 400 KB takes a few hundredths of a second on
any computer, and there is no need for a crypto package or for the openssl program.
"""
from __future__ import annotations

from functools import lru_cache

# Where a byte was before the rows were shifted.
SOURCES = [4 * ((at // 4 - at % 4) % 4) + at % 4 for at in range(16)]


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
    """The S-box and the way back through it."""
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
    return bytes(box), bytes(back)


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
    back = _tables()[1]
    first, *middle, last = _round_keys(bytes(key))
    count = len(data) // 16
    ones = int.from_bytes(b"\1" * count, "little")      # times a byte: this byte once for every block
    high = ones * 0x80

    def double(number: int) -> int:
        """Every byte times 2 in the field of AES."""
        top = number & high
        return (number ^ top) << 1 ^ (top >> 7) * 0x1B

    def unboxed(state: list, round_key: bytes) -> list:
        """The rows shifted back, every byte back through the S-box, then the key of the round."""
        return [int.from_bytes(state[source].to_bytes(count, "little").translate(back), "little") ^ ones * round_key[at]
                for at, source in enumerate(SOURCES)]

    state = [int.from_bytes(data[at::16], "little") ^ ones * last[at] for at in range(16)]
    for round_key in reversed(middle):
        state = unboxed(state, round_key)
        for at in range(0, 16, 4):                      # the inverse mixing of a column: times 14, 11, 13 and 9
            a, b, c, d = state[at:at + 4]
            even, odd = double(double(a ^ c)), double(double(b ^ d))
            a, b, c, d = a ^ even, b ^ odd, c ^ even, d ^ odd
            whole = a ^ b ^ c ^ d
            state[at:at + 4] = (a ^ whole ^ double(a ^ b), b ^ whole ^ double(b ^ c),
                                c ^ whole ^ double(c ^ d), d ^ whole ^ double(d ^ a))
    result = bytearray(len(data))
    for at, number in enumerate(unboxed(state, first)):
        result[at::16] = number.to_bytes(count, "little")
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
