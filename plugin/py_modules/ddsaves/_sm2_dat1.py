"""Stdlib reader for Insomniac DAT1 / serialized-DDL blobs (Spider-Man 2 saves and config assets).

Format notes (verified on owner saves, PlayGround saves and game config/nodegraph assets):
  DAT1 header: magic 0x44415431, type, size, section count, unknown count; then 12-byte section
  table (tag, offset, size), 8*unknown bytes, then a NUL-terminated strings block (field names).
  Serialized object: u32 0, u32 0x03150044, u32 field count, u32 payload size; descriptors
  (u32 name crc, u16 flags, u8 reserved, u8 kind) and u32 name offsets into the strings block;
  values start 4-aligned. Kinds: 0 u8, 1 u16, 2 u32, 4 i8, 5 i16, 6 i32, 8 f32, 9 opaque 8 bytes,
  10 string (u32 len, u32 crc32, u64 crc64, bytes, NUL, pad 4), 13 nested object, 15 bool,
  17 u64, 19 null.
The object layout follows Codex's draft parser (codex/ddsaves/spider_man_2.py); re-checked here.
String crc32 is Insomniac CRC32 (reflected 0xEDB88320 table, init 0xEDB88320, no final xor),
the same value the saves use as dict keys (e.g. mission SaveHash = crc32(MissionName)).
"""
from __future__ import annotations

import struct
import zlib

MAGIC = 0x44415431
OBJ_MARK = 0x03150044
_FMT_CODE = {0: "B", 1: "H", 2: "I", 4: "b", 5: "h", 6: "i", 8: "f", 17: "Q"}
_PRIM = {k: (struct.Struct("<" + v).unpack_from, struct.calcsize("<" + v), v) for k, v in _FMT_CODE.items()}
_OBJ_HDR = struct.Struct("<IIII").unpack_from
_DESC = struct.Struct("<IHBB").unpack_from
_U32 = struct.Struct("<I").unpack_from


def crc32(s: str) -> int:
    """Insomniac CRC32 of a UTF-8 string (verified against stored string crcs in saves)."""
    return zlib.crc32(s.encode("utf-8"), 0xEDB88320 ^ 0xFFFFFFFF) ^ 0xFFFFFFFF


class Dat1:
    def __init__(self, blob: bytes, strict: bool = True):
        self.b = blob
        self._names: dict[int, str] = {}
        magic, self.type, size, count, unknown = struct.unpack_from("<IIIHH", blob)
        if magic != MAGIC or count > 4096 or (strict and size != len(blob)):
            raise ValueError("not a DAT1 blob")
        self.sections: dict[int, tuple[int, int]] = {}
        for i in range(count):
            tag, off, sz = struct.unpack_from("<III", blob, 16 + 12 * i)
            if off + sz > len(blob):
                raise ValueError("DAT1 section out of range")
            self.sections[tag] = (off, sz)
        self.strings_start = 16 + 12 * count + 8 * unknown
        self.strings_end = min(off for off, _ in self.sections.values()) if self.sections else len(blob)

    def name(self, off: int) -> str:
        cached = self._names.get(off)
        if cached is not None:
            return cached
        if not self.strings_start <= off < self.strings_end:
            raise ValueError("field name outside strings block")
        end = self.b.find(b"\x00", off, self.strings_end)
        if end < 0:
            raise ValueError("unterminated field name")
        s = self.b[off:end].decode("utf-8")
        self._names[off] = s
        return s

    def section(self, tag: int):
        off, sz = self.sections[tag]
        return self.obj(off, off + sz)[0]

    def obj(self, offset: int, bound: int, depth: int = 0):
        if depth > 64:
            raise ValueError("DDL nesting too deep")
        b = self.b
        zero, mark, count, size = _OBJ_HDR(b, offset)
        end, p = offset + 16 + size, offset + 16
        if zero or mark != OBJ_MARK or count > 1_000_000 or size < 12 * count or end > bound:
            raise ValueError("invalid serialized object")
        desc = [_DESC(b, p + 8 * i) for i in range(count)]
        p += 8 * count
        noffs = struct.unpack_from(f"<{count}I", b, p) if count else ()
        p += 4 * count
        if count:
            p = (p + 3) & ~3
        out = {}
        names_cache = self._names
        prim = _PRIM
        node = self.node
        next_depth = depth + 1
        for (_crc, flags, reserved, kind), noff in zip(desc, noffs):
            nm = names_cache.get(noff)
            if nm is None:
                nm = self.name(noff)
            n, is_arr = flags >> 4, bool(flags & 1)
            if nm in out or reserved or flags & 14 or (not is_arr and n != 1):
                raise ValueError("unknown DDL descriptor")
            if is_arr:
                if n == 0:
                    if p + 1 > end or b[p] != 0:
                        raise ValueError("nonzero empty array")
                    out[nm], p = [], p + 1
                    continue
                spec = prim.get(kind)
                if spec is not None:
                    total = spec[1] * n
                    e = p + total
                    if e > end:
                        raise ValueError("truncated value")
                    out[nm] = list(struct.unpack_from(f"<{n}{spec[2]}", b, p))
                    p = e
                    continue
                vals = []
                for _ in range(n):
                    v, p = node(kind, p, end, next_depth)
                    vals.append(v)
                out[nm] = vals
            else:
                v, p = node(kind, p, end, next_depth)
                out[nm] = v
        if p > end or (p < end and any(b[p:end])):
            raise ValueError("unparsed nonzero DDL tail")
        return out, end

    def node(self, kind: int, p: int, bound: int, depth: int):
        b = self.b
        spec = _PRIM.get(kind)
        if spec is not None:
            e = p + spec[1]
            if e > bound:
                raise ValueError("truncated value")
            return spec[0](b, p)[0], e
        if kind == 9:
            e = p + 8
            if e > bound:
                raise ValueError("truncated type9")
            return b[p:e].hex(), e
        if kind in (15, 19):
            if p + 1 > bound:
                raise ValueError("truncated bool/null")
            v = b[p]
            if v not in (0, 1) or (kind == 19 and v):
                raise ValueError("invalid bool/null")
            return (bool(v) if kind == 15 else None), p + 1
        if kind == 10:
            if p + 16 > bound:
                raise ValueError("truncated string")
            ln = _U32(b, p)[0]
            e = p + 16 + ((ln + 4) & ~3)
            if ln > 1_000_000 or e > bound or b[p + 16 + ln] != 0:
                raise ValueError("invalid string")
            return b[p + 16:p + 16 + ln].decode("utf-8"), e
        if kind == 13:
            return self.obj(p, bound, depth)
        raise ValueError(f"unsupported DDL kind {kind}")


    def _skip_obj(self, offset: int, bound: int) -> int:
        if offset + 16 > bound:
            raise ValueError("truncated serialized object")
        zero, mark, count, size = _OBJ_HDR(self.b, offset)
        end = offset + 16 + size
        if zero or mark != OBJ_MARK or count > 1_000_000 or size < 12 * count or end > bound:
            raise ValueError("invalid serialized object")
        return end

    def _section_systems(self, tag: int, only: frozenset[str]) -> dict:
        """Fast selective reader for root['Systems']: skips SaveData of unneeded systems in O(1)."""
        off, sz = self.sections[tag]
        bound = off + sz
        b = self.b
        if off + 16 > bound:
            raise ValueError("truncated serialized object")
        zero, mark, count, size = _OBJ_HDR(b, off)
        end, p = off + 16 + size, off + 16
        if zero or mark != OBJ_MARK or count > 1_000_000 or size < 12 * count or end > bound:
            raise ValueError("invalid serialized object")
        desc = [_DESC(b, p + 8 * i) for i in range(count)]
        p += 8 * count
        noffs = struct.unpack_from(f"<{count}I", b, p) if count else ()
        p = ((p + 4 * count) + 3) & ~3 if count else p
        out = {}
        names_cache = self._names
        seen_root = set()
        found_systems = False
        for (_crc, flags, reserved, kind), noff in zip(desc, noffs):
            nm = names_cache.get(noff)
            if nm is None:
                nm = self.name(noff)
            n, is_arr = flags >> 4, bool(flags & 1)
            if nm in seen_root or reserved or flags & 14 or (not is_arr and n != 1):
                raise ValueError("unknown DDL descriptor")
            seen_root.add(nm)
            if nm == "Systems" and not is_arr and kind == 13:
                found_systems = True
                # Parse Systems container selectively per child system
                if p + 16 > end:
                    raise ValueError("truncated serialized object")
                s_zero, s_mark, s_cnt, s_sz = _OBJ_HDR(b, p)
                s_end, sp = p + 16 + s_sz, p + 16
                if s_zero or s_mark != OBJ_MARK or s_cnt > 1_000_000 or s_sz < 12 * s_cnt or s_end > end:
                    raise ValueError("invalid serialized object")
                s_desc = [_DESC(b, sp + 8 * i) for i in range(s_cnt)]
                sp += 8 * s_cnt
                s_noffs = struct.unpack_from(f"<{s_cnt}I", b, sp) if s_cnt else ()
                sp = ((sp + 4 * s_cnt) + 3) & ~3 if s_cnt else sp
                seen_sys = set()
                for (_sc, s_fl, s_res, s_kind), snoff in zip(s_desc, s_noffs):
                    snm = names_cache.get(snoff)
                    if snm is None:
                        snm = self.name(snoff)
                    if snm in seen_sys or s_res or s_fl & 14 or (s_fl & 1) or (s_fl >> 4) != 1 or s_kind != 13:
                        raise ValueError("unknown DDL descriptor")
                    seen_sys.add(snm)
                    # Peek/parse single system entry: SaveName + SaveData
                    if sp + 16 > s_end:
                        raise ValueError("truncated serialized object")
                    e_zero, e_mark, e_cnt, e_sz = _OBJ_HDR(b, sp)
                    e_end, ep = sp + 16 + e_sz, sp + 16
                    if e_zero or e_mark != OBJ_MARK or e_cnt > 1_000_000 or e_sz < 12 * e_cnt or e_end > s_end:
                        raise ValueError("invalid serialized object")
                    e_desc = [_DESC(b, ep + 8 * i) for i in range(e_cnt)]
                    ep += 8 * e_cnt
                    e_noffs = struct.unpack_from(f"<{e_cnt}I", b, ep) if e_cnt else ()
                    ep = ((ep + 4 * e_cnt) + 3) & ~3 if e_cnt else ep
                    save_name = None
                    save_data = None
                    # Quick pre-check: if SaveName appears before SaveData (standard layout), skip SaveData in O(1)
                    e_names = [names_cache[no] if no in names_cache else self.name(no) for no in e_noffs]
                    if len(set(e_names)) != len(e_names):
                        raise ValueError("unknown DDL descriptor")
                    has_arr = any(e_fl & 1 for (_ec, e_fl, _er, _ek) in e_desc)
                    if not has_arr and "SaveName" in e_names and "SaveData" in e_names and e_names.index("SaveName") < e_names.index("SaveData"):
                        for (_ec, e_fl, e_res, e_kind), enm in zip(e_desc, e_names):
                            if e_res or e_fl & 14 or (e_fl >> 4) != 1:
                                raise ValueError("unknown DDL descriptor")
                            if enm == "SaveName":
                                save_name, ep = self.node(e_kind, ep, e_end, 3)
                            elif enm == "SaveData" and e_kind == 13:
                                if save_name in only:
                                    save_data, ep = self.obj(ep, e_end, 3)
                                else:
                                    ep = self._skip_obj(ep, e_end)
                            elif e_kind == 13 and save_name not in only:
                                ep = self._skip_obj(ep, e_end)
                            else:
                                _, ep = self.node(e_kind, ep, e_end, 3)
                        if ep > e_end or (ep < e_end and any(b[ep:e_end])):
                            raise ValueError("unparsed nonzero DDL tail")
                    else:
                        entry, _ = self.obj(sp, s_end, 2)
                        save_name = entry.get("SaveName")
                        save_data = entry.get("SaveData") if save_name in only else None
                    if save_name in only and isinstance(save_data, dict) and "Obj" in save_data:
                        out[save_name] = save_data["Obj"]
                    sp = e_end
                if sp > s_end or (sp < s_end and any(b[sp:s_end])):
                    raise ValueError("unparsed nonzero DDL tail")
                p = s_end
            elif not is_arr and kind == 13:
                p = self._skip_obj(p, end)
            else:
                if is_arr:
                    if n == 0:
                        if p + 1 > end or b[p] != 0:
                            raise ValueError("nonzero empty array")
                        p += 1
                    else:
                        spec = _PRIM.get(kind)
                        if spec is not None:
                            e = p + spec[1] * n
                            if e > end:
                                raise ValueError("truncated value")
                            p = e
                        else:
                            for _ in range(n):
                                _, p = self.node(kind, p, end, 1)
                else:
                    _, p = self.node(kind, p, end, 1)
        if p > end or (p < end and any(b[p:end])):
            raise ValueError("unparsed nonzero DDL tail")
        if not found_systems:
            raise KeyError("Systems")
        return out


def save_systems(blob: bytes, *, only: frozenset[str] | set[str] | tuple[str, ...] | None = None) -> dict:
    """{SaveName: SaveData.Obj} for systems in every section of a SM2 save.

    When `only` is supplied, SaveData subtrees of unneeded systems are validated by
    their 16-byte header and skipped in O(1) without allocating Python dicts.
    """
    d = Dat1(blob)
    if d.type != 9:
        raise ValueError("not a SM2 save DAT1")
    wanted = frozenset(only) if only is not None else None
    out = {}
    for tag in d.sections:
        if wanted is not None:
            out.update(d._section_systems(tag, wanted))
        else:
            root = d.section(tag)
            for s in root["Systems"].values():
                out[s["SaveName"]] = s["SaveData"]["Obj"]
    return out
