"""Hades (AppID 1145360): read-only, stdlib reader for Profile*.sav.

Supergiant saves the entire Lua global state via ``luabins.save(saveTable)``
(Hades/Content/Scripts/Main.lua, line 1035).  The resulting file is a raw
luabins binary blob — no header, no compression — containing a single TABLE
value whose keys are the global variable names.

Luabins wire format (all integers little-endian):
  0x00  NIL
  0x01  FALSE
  0x02  TRUE
  0x03  NUMBER  <8-byte IEEE-754 double>
  0x04  STRING  <u32 byte-length> <utf-8 bytes>
  0x05  TABLE   <u32 pair-count>  <key value> ...  (pairs, NOT terminated by NIL)

The card reads two values from ``GameState``:
  * ``RunHistory``  (TABLE whose length is the total run count)
  * ``RunHistory[n].Cleared`` (BOOL) for the clear count

Both are monotonically increasing over a playthrough and therefore candidates
for proven facts — but *only once real sequential saves are available*.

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

APPID = 1145360
# Windows: %USERPROFILE%\Saved Games\Hades\Saves\Profile1.sav
# Proton:  compatdata/1145360/pfx/drive_c/users/steamuser/Saved Games/Hades/Saves/Profile1.sav
WIN_SUB = "Saved Games/Hades/Saves"
SAV_GLOB = "Profile*.sav"
MAX_BYTES = 64 * 1024 * 1024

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
            raise ValueError("truncated save")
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
        length = buf.u32()
        return buf.read(length).decode("utf-8", errors="replace")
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


def _decode(data: bytes) -> dict:
    buf = _Buf(data)
    value = _decode_value(buf, 0)
    if not isinstance(value, dict):
        raise ValueError("top-level value is not TABLE")
    return value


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
        root = _decode(data)
    except (ValueError, struct.error):
        return _empty()

    game_state = root.get("GameState")
    if not isinstance(game_state, dict):
        return _empty()

    run_history = game_state.get("RunHistory")
    run_count = len(run_history) if isinstance(run_history, dict) else None
    clear_count = None
    if isinstance(run_history, dict):
        clear_count = sum(
            1 for run in run_history.values()
            if isinstance(run, dict) and run.get("Cleared") is True
        )

    progress = {"run_count": run_count, "clear_count": clear_count}
    out = _empty()
    out["progress"] = progress
    out["unproven"] = [k for k, v in progress.items() if v is not None]
    return out


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=2))
