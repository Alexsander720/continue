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
    at, end, total = 0, len(block), 0
    try:
        while at < end:
            token = block[at]
            at += 1
            count = token >> 4
            if count:
                if count == 15:
                    more = 255
                    while more == 255:
                        more = block[at]
                        at += 1
                        count += more
                total += count
                if at + count > end:
                    raise SaveFormatError("LZ4: literals run past the end")
                if total > limit:
                    raise SaveFormatError("LZ4: unpacked size bound")
                out += block[at:at + count]
                at += count
            if at == end:   # the last sequence has only literals
                break
            distance = block[at] | block[at + 1] << 8
            at += 2
            count = (token & 15) + 4
            if count == 19:
                more = 255
                while more == 255:
                    more = block[at]
                    at += 1
                    count += more
            start = total - distance
            total += count
            if distance == 0 or start < 0:
                raise SaveFormatError("LZ4: a copy from before the start")
            if total > limit:
                raise SaveFormatError("LZ4: unpacked size bound")
            if distance >= count:
                out += out[start:start + count]
            else:
                out += (out[start:] * (count // distance + 1))[:count]
    except IndexError as error:
        raise SaveFormatError("LZ4: truncated block") from error
    if size is not None and len(out) != size:
        raise SaveFormatError("LZ4: unpacked size differs")
    return bytes(out)
