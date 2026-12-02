"""Hades II (AppID 1145350): read-only, stdlib reader for Profile*.sav.

Supergiant saves the entire Lua global state via ``savebinary(saveTable)``
(Hades II/Content/Scripts/SaveLogic.lua, line 244).  On load, the engine
calls ``luabins.load(data)`` (SaveLogic.lua line 272), confirming the wire
format is luabins.  Community-confirmed: the file on disk may be LZ4-block
compressed (pure Python decompressor provided here; zero third-party deps).

Auto-detected format:
  1. If the first byte is 0x05 (TABLE) → raw luabins (same as Hades 1).
  2. If the magic is 0x184D2204 (LZ4 frame) → LZ4-decompress then luabins.
  3. Otherwise → unrecognised, return empty card.

Luabins wire format (all integers little-endian):
  0x00 NIL | 0x01 FALSE | 0x02 TRUE
  0x03 NUMBER <f64> | 0x04 STRING <u32><bytes> | 0x05 TABLE <u32><kv…>

Key paths in ``GameState`` (from SaveLogic.lua GlobalSaveWhitelist and
RunLogic.lua StartNewRun / RecordRunStats):
  GameState.RunHistory           sequential-integer-keyed array of past runs
  GameState.CompletedRunsCache   = #RunHistory (integer)
  GameState.ClearedRunsCache     number of successful underworld+surface clears

Status: **BLOCKED** (awaiting 3+ sequential playthrough saves).
See proof.md for save paths, block entropy, and what must be provided.
"""
from __future__ import annotations
import os
import struct
from pathlib import Path

try:
    from ddsaves._common import proton_user, newest, read_bytes
except ImportError:  # pragma: no cover
    proton_user = None

    def newest(paths):
        best = None
        for p in paths:
            if p.is_file() and (best is None or p.stat().st_mtime > best.stat().st_mtime):
                best = p
        return best

    def read_bytes(path):
        return Path(path).read_bytes()

APPID = 1145350
# Windows: %USERPROFILE%\Saved Games\Hades II\Saves\Profile1.sav
# Proton:  compatdata/1145350/pfx/drive_c/users/steamuser/Saved Games/Hades II/Saves/Profile1.sav
WIN_SUB = "Saved Games/Hades II/Saves"
SAV_GLOB = "Profile*.sav"
MAX_BYTES = 64 * 1024 * 1024
LZ4_FRAME_MAGIC = 0x184D2204

# --- pure-stdlib LZ4 block decompressor --------------------------------------

def _lz4_decompress_block(src: bytes, max_output: int = MAX_BYTES) -> bytes:
    """Decompress one LZ4 block (no frame header).  Raises ValueError on error."""
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]; i += 1
        lit_len = (token >> 4) & 0x0F
        if lit_len == 15:
            while i < n:
                extra = src[i]; i += 1
                lit_len += extra
                if extra != 255:
                    break
        if i + lit_len > n:
            raise ValueError("LZ4 literal overrun")
        out += src[i:i + lit_len]; i += lit_len
        if len(out) > max_output:
            raise ValueError("LZ4 output too large")
        if i >= n:
            break
        if i + 2 > n:
            raise ValueError("LZ4 offset missing")
        offset = src[i] | (src[i + 1] << 8); i += 2
        if offset == 0:
            raise ValueError("LZ4 zero offset")
        match_len = (token & 0x0F) + 4
        if match_len == 4 + 15:
            while i < n:
                extra = src[i]; i += 1
                match_len += extra
                if extra != 255:
                    break
        start = len(out) - offset
        if start < 0:
            raise ValueError("LZ4 offset beyond output")
        for _ in range(match_len):
            out.append(out[start])
            start += 1
        if len(out) > max_output:
            raise ValueError("LZ4 output too large")
    return bytes(out)


def _lz4_decompress_frame(data: bytes) -> bytes:
    """Decompress an LZ4 frame (magic + FLG + BD + blocks + end-mark)."""
    pos = 0

    def _read(n: int) -> bytes:
        nonlocal pos
        chunk = data[pos:pos + n]
        if len(chunk) != n:
            raise ValueError("LZ4 frame truncated")
        pos += n
        return chunk

    magic = struct.unpack_from("<I", _read(4))[0]
    if magic != LZ4_FRAME_MAGIC:
        raise ValueError(f"not an LZ4 frame: magic={magic:#010x}")

    flg = _read(1)[0]
    _bd = _read(1)[0]
    version = (flg >> 6) & 0x03
    b_indep = (flg >> 5) & 0x01
    b_checksum = (flg >> 4) & 0x01
    c_size = (flg >> 3) & 0x01
    c_checksum = (flg >> 2) & 0x01
    if version != 1:
        raise ValueError(f"unsupported LZ4 FLG version {version}")
    if c_size:
        _read(8)
    _read(1)  # header checksum (skip)

    output = bytearray()
    while True:
        raw_size = struct.unpack_from("<I", _read(4))[0]
        if raw_size == 0:
            break
        is_uncompressed = bool(raw_size & 0x80000000)
        block_size = raw_size & 0x7FFFFFFF
        block_data = _read(block_size)
        if b_checksum:
            _read(4)
        if is_uncompressed:
            output += block_data
        else:
            output += _lz4_decompress_block(block_data, MAX_BYTES - len(output))
        if len(output) > MAX_BYTES:
            raise ValueError("LZ4 output too large")
    if c_checksum:
        _read(4)
    return bytes(output)


# --- luabins decoder ----------------------------------------------------------

_NIL, _FALSE, _TRUE, _NUMBER, _STRING, _TABLE = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05


class _Buf:
    __slots__ = ("data", "pos")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        end = self.pos + n
        chunk = self.data[self.pos:end]
        if len(chunk) != n:
            raise ValueError("truncated")
        self.pos = end
        return chunk

    def u8(self) -> int:
        return self.read(1)[0]

    def u32(self) -> int:
        return struct.unpack_from("<I", self.read(4))[0]

    def f64(self) -> float:
        return struct.unpack_from("<d", self.read(8))[0]


def _decode_value(buf: _Buf, depth: int):
    if depth > 64:
        raise ValueError("nesting depth exceeded")
    t = buf.u8()
    if t == _NIL:
        return None
    if t == _FALSE:
        return False
    if t == _TRUE:
        return True
    if t == _NUMBER:
        return buf.f64()
    if t == _STRING:
        return buf.read(buf.u32()).decode("utf-8", errors="replace")
    if t == _TABLE:
        count = buf.u32()
        tbl = {}
        for _ in range(count):
            k = _decode_value(buf, depth + 1)
            v = _decode_value(buf, depth + 1)
            if k is not None:
                tbl[k] = v
        return tbl
    raise ValueError(f"unknown luabins type 0x{t:02x}")


def _decode_luabins(data: bytes) -> dict:
    buf = _Buf(data)
    value = _decode_value(buf, 0)
    if not isinstance(value, dict):
        raise ValueError("top-level is not TABLE")
    return value


def _decode_save(data: bytes) -> dict:
    """Detect format (raw luabins or LZ4 frame), decompress if needed, decode."""
    if not data:
        raise ValueError("empty save")
    if len(data) >= 4 and struct.unpack_from("<I", data)[0] == LZ4_FRAME_MAGIC:
        payload = _lz4_decompress_frame(data)
        return _decode_luabins(payload)
    if data[0] == _TABLE:
        return _decode_luabins(data)
    raise ValueError(f"unrecognised save format (first byte 0x{data[0]:02x})")


# --- save discovery -----------------------------------------------------------

def _candidate_files() -> list:
    out = []
    up = os.environ.get("USERPROFILE")
    if up:
        base = Path(up) / WIN_SUB
        out.extend(base.glob(SAV_GLOB))
    if proton_user is not None:
        for pfx in proton_user(APPID):
            out.extend((pfx / WIN_SUB).glob(SAV_GLOB))
    return [p for p in out if p.is_file() and not p.is_symlink()]


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if p.is_file():
            return p if not p.is_symlink() else None
        if p.is_dir():
            return newest(q for q in p.glob(SAV_GLOB) if not q.is_symlink())
        return None
    return newest(_candidate_files())


# --- card builder -------------------------------------------------------------

def _empty() -> dict:
    return {
        "place": None, "chapter": None, "objective": None,
        "progress": {}, "facts": [], "proven": [], "unproven": [], "fact_sources": {},
    }


def read(path_or_dir=None) -> dict:
    path = find(path_or_dir)
    if path is None:
        return _empty()
    try:
        if path.is_symlink():
            return _empty()
        if path.stat().st_size > MAX_BYTES:
            return _empty()
        data = read_bytes(path)
    except OSError:
        return _empty()

    try:
        root = _decode_save(data)
    except (ValueError, struct.error):
        return _empty()

    game_state = root.get("GameState")
    if not isinstance(game_state, dict):
        return _empty()

    run_history = game_state.get("RunHistory")
    run_count = None
    if isinstance(run_history, (dict, list)):
        run_count = len(run_history)
    elif isinstance(game_state.get("CompletedRunsCache"), (int, float)):
        v = game_state["CompletedRunsCache"]
        if isinstance(v, float) and v == int(v):
            run_count = int(v)

    clear_count = None
    if isinstance(game_state.get("ClearedRunsCache"), (int, float)):
        v = game_state["ClearedRunsCache"]
        if isinstance(v, float) and v == int(v):
            clear_count = int(v)
    elif isinstance(run_history, (dict, list)):
        clears = sum(
            1 for run in (run_history.values() if isinstance(run_history, dict) else run_history)
            if isinstance(run, dict) and run.get("Cleared") is True
        )
        clear_count = clears

    progress = {"run_count": run_count, "clear_count": clear_count}
    out = _empty()
    out["progress"] = progress
    out["unproven"] = [k for k, v in progress.items() if v is not None]
    return out


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=2))
