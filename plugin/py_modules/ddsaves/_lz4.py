"""One raw LZ4 block, the way games write it into a save: no frame, no size in front."""
from __future__ import annotations

from ddsaves._engines import SaveFormatError

MAX_SIZE = 64 * 1024 * 1024


def unpack(block: bytes, size: int | None = None, limit: int = MAX_SIZE) -> bytes:
    """`size` is what the game says the unpacked block takes; anything else means a damaged file."""
    if size is not None:
        if not 0 <= size <= limit:
            raise SaveFormatError("LZ4: unpacked size bound")
        limit = size
    out = bytearray()
    at, end = 0, len(block)
    try:
        while at < end:
            token = block[at]
            at += 1
            count = token >> 4
            if count == 15:
                while True:
                    more = block[at]
                    at += 1
                    count += more
                    if more != 255:
                        break
            if at + count > end:
                raise SaveFormatError("LZ4: literals run past the end")
            if len(out) + count > limit:
                raise SaveFormatError("LZ4: unpacked size bound")
            out += block[at:at + count]
            at += count
            if at == end:   # the last sequence has only literals
                break
            distance = block[at] | block[at + 1] << 8
            at += 2
            count = (token & 15) + 4
            if count == 19:
                while True:
                    more = block[at]
                    at += 1
                    count += more
                    if more != 255:
                        break
            start = len(out) - distance
            if distance == 0 or start < 0:
                raise SaveFormatError("LZ4: a copy from before the start")
            if len(out) + count > limit:
                raise SaveFormatError("LZ4: unpacked size bound")
            if distance >= count:
                out += out[start:start + count]
            else:
                piece = bytes(out[start:])
                out += (piece * (count // distance + 1))[:count]
    except IndexError as error:
        raise SaveFormatError("LZ4: truncated block") from error
    if size is not None and len(out) != size:
        raise SaveFormatError("LZ4: unpacked size differs")
    return bytes(out)
