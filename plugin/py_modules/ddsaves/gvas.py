"""Reader of Unreal's GVAS (SaveGame) without packages: UE4, UE5 and UE 5.4+, whose tags carry full type names.

read(bytes, only=None) -> {"header": {...}, "class": str, "props": {name: value}}
Values: numbers, strings, bool; structs are dicts, arrays are lists, a map is a list of pairs [key, value].
A value of an unknown type is skipped by the size in its tag (every tag carries one), so a single odd type does not
break the rest.
"""
from __future__ import annotations

import re
import struct
from typing import Any, Dict, Optional

COMPLETE_TYPE_NAME = 1012  # EUnrealEngineObjectUE5Version::PROPERTY_TAG_COMPLETE_TYPE_NAME
MAX_TYPE_DEPTH = 32
MAX_TYPE_CHILDREN = 16
MAX_ARRAY_ITEMS = 1_000_000
MAX_STRING_BYTES = 64 * 1024 * 1024
MAX_VALUE_DEPTH = 128
MAX_VALUE_NODES = 2_000_000
# Packed bytes reuse Python's byte integers, but their result lists still cost
# one pointer per byte. Bound that allocation across the entire reader, apart
# from recursive/other primitive nodes (photo albums contain megabytes of JPEGs).
MAX_BYTE_ARRAY_ITEMS = 8_000_000

_UNWRAP_RE = re.compile(r"_\d+(_[0-9A-F]{32})?$")
_RECORD_RE = re.compile(rb"(.{4})([A-Za-z][A-Za-z0-9_]{2,63})\x00(.{4})\x00", re.S)

_I32 = struct.Struct("<i").unpack_from
_U32 = struct.Struct("<I").unpack_from
_I64 = struct.Struct("<q").unpack_from
_U64 = struct.Struct("<Q").unpack_from
_I16 = struct.Struct("<h").unpack_from
_I8 = struct.Struct("<b").unpack_from
_F32 = struct.Struct("<f").unpack_from
_F64 = struct.Struct("<d").unpack_from
_HDR_ENG = struct.Struct("<HHH").unpack_from

# structs written as plain binary and not as a list of properties: name -> (struct format, size)
NATIVE = {
    "Vector": "<3d", "Rotator": "<3d", "Quat": "<4d", "Vector2D": "<2d", "Vector4": "<4d",
    "LinearColor": "<4f", "Color": "<4B", "IntPoint": "<2i", "IntVector": "<3i",
    "DateTime": "<q", "Timespan": "<q", "Guid": "<16s",
}
_NATIVE_STRUCT = {k: (struct.Struct(fmt).unpack_from, struct.calcsize(fmt)) for k, fmt in NATIVE.items()}
_ARRAY_PACK = {
    "IntProperty": ("i", 4),
    "UInt32Property": ("I", 4),
    "FloatProperty": ("f", 4),
    "Int64Property": ("q", 8),
    "UInt64Property": ("Q", 8),
    "DoubleProperty": ("d", 8),
    "Int16Property": ("h", 2),
    "Int8Property": ("b", 1),
}


class BudgetError(ValueError):
    """The shared recursive parsing budget was exhausted."""


class BoundsError(ValueError):
    """A property extends beyond its enclosing payload."""


class Reader:
    __slots__ = ("b", "p", "ue5", "_n", "_depth", "_remaining", "_byte_remaining")

    def __init__(self, b: bytes, ue5: int = 0):
        self.b, self.p, self.ue5, self._n = b, 0, ue5, len(b)
        self._depth, self._remaining = 0, MAX_VALUE_NODES
        self._byte_remaining = MAX_BYTE_ARRAY_ITEMS

    def _charge(self, nodes=1):
        if nodes > self._remaining:
            raise BudgetError("gvas: node budget exceeded")
        self._remaining -= nodes

    def _enter(self):
        self._charge()
        if self._depth >= MAX_VALUE_DEPTH:
            raise BudgetError("gvas: nesting budget exceeded")
        self._depth += 1

    def i32(self):
        p = self.p
        if p + 4 > self._n:
            raise ValueError(f"gvas: i32 cut short at {p}")
        self.p = p + 4
        return _I32(self.b, p)[0]

    def u8(self):
        p = self.p
        if p >= self._n:
            raise ValueError(f"gvas: u8 cut short at {p}")
        self.p = p + 1
        return self.b[p]

    def fstr(self) -> str:
        p = self.p
        if p + 4 > self._n:
            raise ValueError(f"gvas: i32 cut short at {p}")
        n = _I32(self.b, p)[0]
        p += 4
        if n == 0:
            self.p = p
            return ""
        if n < 0:
            need = -n * 2
            if need > MAX_STRING_BYTES or p + need > self._n:
                raise ValueError(f"gvas: invalid string length {n}")
            s = self.b[p:p + need - 2].decode("utf-16-le", "replace")
            self.p = p + need
            return s
        if n > MAX_STRING_BYTES + 1 or p + n > self._n:
            raise ValueError(f"gvas: invalid string length {n}")
        s = self.b[p:p + n - 1].decode("utf-8", "replace")
        self.p = p + n
        return s

    # -- type of a property --
    def type_tree(self, _depth: int = 0):
        """UE 5.4+: FPropertyTypeName, a node (name, number of children), recursive."""
        if _depth > MAX_TYPE_DEPTH:
            raise ValueError("gvas: type_tree too deep")
        name = self.fstr()
        n = self.i32()
        if n < 0 or n > MAX_TYPE_CHILDREN:
            raise ValueError(f"gvas: invalid number of children {n}")
        if n == 0:
            return [name]
        return [name] + [self.type_tree(_depth + 1) for _ in range(n)]

    def _skip(self, n: int):
        if n < 0 or self.p + n > self._n:
            raise ValueError(f"gvas: skip of {n} bytes cut short at {self.p}")
        self.p += n

    def tag(self) -> Optional[Dict[str, Any]]:
        name = self.fstr()
        if name == "None" or name == "":
            return None
        t: Dict[str, Any] = {"name": name}
        if self.ue5 >= COMPLETE_TYPE_NAME:
            tree = self.type_tree()
            t["tree"] = tree
            t["type"] = tree[0]
            sz = self.i32()
            if sz < 0:
                raise ValueError(f"gvas: negative size {sz}")
            t["size"] = sz
            flags = self.u8()
            if flags & 0x01:
                t["index"] = self.i32()
            if flags & 0x02:
                self._skip(16)
            if flags & 0x04:
                ext = self.u8()
                if ext & 0x02:  # OverridableInformation
                    self._skip(2)
            t["bool"] = bool(flags & 0x10)
        else:
            ty = self.fstr()
            t["type"] = ty
            sz = self.i32()
            if sz < 0:
                raise ValueError(f"gvas: negative size {sz}")
            t["size"] = sz
            t["index"] = self.i32()
            if ty == "StructProperty":
                t["tree"] = [ty, [self.fstr()]]
                self._skip(16)
            elif ty == "BoolProperty":
                t["bool"] = bool(self.u8())
                t["tree"] = [ty]
            elif ty in ("ByteProperty", "EnumProperty", "ArrayProperty", "SetProperty"):
                t["tree"] = [ty, [self.fstr()]]
            elif ty == "MapProperty":
                t["tree"] = [ty, [self.fstr()], [self.fstr()]]
            else:
                t["tree"] = [ty]
            if self.u8():
                self._skip(16)
        return t

    # -- values --
    def props(self, end: Optional[int] = None, only: Any = None) -> Dict[str, Any]:
        limit = self._n if end is None else end
        if not self.p <= limit <= self._n:
            raise BoundsError("gvas: invalid property bounds")
        self._enter()
        enclosing = self._n
        self._n = limit
        try:
            return self._props(limit, only)
        finally:
            self._n = enclosing
            self._depth -= 1

    def _props(self, end, only):
        out: Dict[str, Any] = {}
        only_map = only if isinstance(only, dict) else None
        while end is None or self.p < end:
            try:
                t = self.tag()
            except BudgetError:
                raise
            except (ValueError, IndexError, struct.error) as exc:
                raise BoundsError("gvas: property header exceeds enclosing bounds") from exc
            if self.p > end:
                raise BoundsError("gvas: property header exceeds enclosing bounds")
            if t is None:
                break
            start = self.p
            size = t["size"]
            if start + size > end:
                raise BoundsError("gvas: property payload exceeds enclosing bounds")
            sub_only = None
            if only is not None:
                name = t["name"]
                if name in only:
                    sub_only = only_map[name] if only_map is not None else None
                else:
                    base = _UNWRAP_RE.sub("", name) if "_" in name else name
                    if base in only:
                        sub_only = only_map[base] if only_map is not None else None
                    else:
                        if start + size > self._n:
                            raise ValueError(f"gvas: skip of {size} bytes cut short at {start}")
                        self.p = start + size
                        continue
            try:
                v = self.value(t["tree"], size, t, False, sub_only)
            except (BudgetError, BoundsError):
                raise
            except Exception:
                v = None
            if self.p > start + size:
                raise BoundsError("gvas: property cursor overrun")
            self.p = start + size
            idx = t.get("index")
            key = f"{t['name']}[{idx}]" if idx else t["name"]
            out[key] = v
        return out

    def struct_name(self, tree) -> str:
        if len(tree) > 1 and tree[1]:
            return tree[1][0]
        return ""

    def value(self, tree, size: Optional[int], t: Optional[dict] = None, in_container: bool = False, only: Any = None):
        # None means an unknown-length container element; zero is an empty tagged payload.
        limit = self._n if size is None else self.p + size
        if not self.p <= limit <= self._n:
            raise BoundsError("gvas: value exceeds enclosing bounds")
        self._enter()
        enclosing = self._n
        self._n = limit
        try:
            return self._value(tree, size, t, in_container, only)
        finally:
            overrun = self.p > limit
            self._n = enclosing
            self._depth -= 1
            if overrun:
                raise BoundsError("gvas: value cursor overrun")

    def _value(self, tree, size, t, in_container, only):
        ty = tree[0]
        if ty == "BoolProperty":
            return bool(t.get("bool")) if (t and not in_container) else bool(self.u8())
        if ty == "IntProperty":
            return self.i32()
        if ty == "UInt32Property":
            p = self.p
            if p + 4 > self._n:
                raise ValueError(f"gvas: UInt32 cut short at {p}")
            self.p = p + 4
            return _U32(self.b, p)[0]
        if ty == "Int64Property":
            p = self.p
            if p + 8 > self._n:
                raise ValueError(f"gvas: Int64 cut short at {p}")
            self.p = p + 8
            return _I64(self.b, p)[0]
        if ty == "UInt64Property":
            p = self.p
            if p + 8 > self._n:
                raise ValueError(f"gvas: UInt64 cut short at {p}")
            self.p = p + 8
            return _U64(self.b, p)[0]
        if ty == "Int16Property":
            p = self.p
            if p + 2 > self._n:
                raise ValueError(f"gvas: Int16 cut short at {p}")
            self.p = p + 2
            return _I16(self.b, p)[0]
        if ty == "Int8Property":
            p = self.p
            if p >= self._n:
                raise ValueError(f"gvas: Int8 cut short at {p}")
            self.p = p + 1
            return _I8(self.b, p)[0]
        if ty == "FloatProperty":
            p = self.p
            if p + 4 > self._n:
                raise ValueError(f"gvas: Float cut short at {p}")
            self.p = p + 4
            return _F32(self.b, p)[0]
        if ty == "DoubleProperty":
            p = self.p
            if p + 8 > self._n:
                raise ValueError(f"gvas: Double cut short at {p}")
            self.p = p + 8
            return _F64(self.b, p)[0]
        if ty in ("StrProperty", "NameProperty", "ObjectProperty", "SoftObjectProperty", "EnumProperty"):
            s = self.fstr()
            if ty == "SoftObjectProperty":
                self.fstr()
            return s
        if ty == "ByteProperty":
            enum = self.struct_name(tree)
            if enum and enum != "None":
                return self.fstr()
            if not in_container and size and size > 1:
                return self.fstr()
            return self.u8()
        if ty == "TextProperty":
            return self.text()
        if ty == "StructProperty":
            sname = self.struct_name(tree)
            native = _NATIVE_STRUCT.get(sname)
            if native is not None:
                unpack_fn, nsz = native
                p = self.p
                if p + nsz > self._n:
                    raise ValueError(f"gvas: {sname} cut short at {p}")
                v = unpack_fn(self.b, p)
                self.p = p + nsz
                return v[0] if len(v) == 1 else list(v)
            return self.props(None if size is None else self.p + size, only=only)
        if ty in ("ArrayProperty", "SetProperty"):
            if ty == "SetProperty":
                self.i32()
            n = self.i32()
            if n < 0 or n > MAX_ARRAY_ITEMS or n > self._n - self.p:
                raise ValueError(f"gvas: invalid number of elements {n}")
            inner = tree[1] if len(tree) > 1 else ["?"]
            if self.ue5 < COMPLETE_TYPE_NAME and inner[0] == "StructProperty" and ty == "ArrayProperty":
                # the old format puts a dummy tag with the name of the struct before the elements
                self.fstr(); self.fstr(); self.i32(); self.i32()
                sname = self.fstr()
                self._skip(16 + 1)
                inner = ["StructProperty", [sname]]
            ity = inner[0]
            if ity == "ByteProperty":
                enum = inner[1][0] if (len(inner) > 1 and inner[1]) else ""
                if not enum or enum == "None":
                    p = self.p
                    if p + n > self._n:
                        raise ValueError(f"gvas: ByteProperty[{n}] cut short at {p}")
                    self.p = p + n
                    if n > self._byte_remaining:
                        raise BudgetError("gvas: byte array budget exceeded")
                    self._byte_remaining -= n
                    return list(self.b[p:p + n])
            elif ity == "BoolProperty":
                p = self.p
                if p + n > self._n:
                    raise ValueError(f"gvas: BoolProperty[{n}] cut short at {p}")
                self.p = p + n
                self._charge(n)
                return [bool(x) for x in self.b[p:p + n]]
            elif ity in _ARRAY_PACK:
                code, item_sz = _ARRAY_PACK[ity]
                need = n * item_sz
                p = self.p
                if p + need > self._n:
                    raise ValueError(f"gvas: {ity}[{n}] cut short at {p}")
                self.p = p + need
                self._charge(n)
                return list(struct.unpack_from(f"<{n}{code}", self.b, p))
            return [self.value(inner, None, None, True) for _ in range(n)]
        if ty == "MapProperty":
            self.i32()  # removed ones
            n = self.i32()
            if n < 0 or n > MAX_ARRAY_ITEMS or n > self._n - self.p:
                raise ValueError(f"gvas: invalid number of pairs {n}")
            kt = tree[1] if len(tree) > 1 else ["?"]
            vt = tree[2] if len(tree) > 2 else ["?"]
            return [[self.value(kt, None, None, True), self.value(vt, None, None, True)] for _ in range(n)]
        raise ValueError(ty)

    def text(self):
        p = self.p
        if p + 5 > self._n:
            raise ValueError(f"gvas: FText cut short at {p}")
        ht = self.b[p + 4]
        self.p = p + 5
        if ht == 0xFF:  # None
            if self.i32():
                return self.fstr()
            return ""
        if ht == 0:  # Base: namespace, key, source
            ns, key, src = self.fstr(), self.fstr(), self.fstr()
            return {"ns": ns, "key": key, "src": src}
        if ht == 11:  # StringTableEntry
            return {"table": self.fstr(), "key": self.fstr()}
        raise ValueError(f"FText history {ht}")


def read(b: bytes, *, only: Any = None, reader_cls=Reader) -> Dict[str, Any]:
    if b[:4] != b"GVAS":
        raise ValueError("not GVAS")
    try:
        r = reader_cls(b)
        r.p = 4
        h: Dict[str, Any] = {"save_version": r.i32(), "ue4": r.i32()}
        if h["save_version"] >= 3:
            h["ue5"] = r.i32()
        if r.p + 10 > r._n:
            raise ValueError("gvas: header cut short")
        h["engine"] = _HDR_ENG(b, r.p)
        r.p += 10
        h["branch"] = r.fstr()
        h["custom_format"] = r.i32()
        n = r.i32()
        if n < 0 or n > MAX_ARRAY_ITEMS or r.p + n * 20 > r._n:
            raise ValueError(f"gvas: invalid number of custom_format {n}")
        r.p += n * 20
        cls = r.fstr()
        r.ue5 = h.get("ue5", 0)
        # UE 5.4+ (ue5 >= 1012) writes one more byte after the class (serialization flags); skipped when it is 0
        if r.ue5 >= COMPLETE_TYPE_NAME and r.p < r._n and b[r.p] == 0:
            if r.p + 5 > r._n:
                raise ValueError("gvas: serialization flags cut short")
            marker = _I32(b, r.p + 1)[0]
            if 0 < marker < 256:
                r.p += 1
        return {"header": h, "class": cls, "props": r.props(only=only)}
    except (IndexError, struct.error) as e:
        raise ValueError(f"gvas: data cut short ({e})")


def unwrap(v):
    """Drop the suffixes "_0" and "_12_GUID" of keys: QuestStatuses_0 -> QuestStatuses."""
    if isinstance(v, dict):
        return {(_UNWRAP_RE.sub("", k) if "_" in k else k): unwrap(x) for k, x in v.items()}
    if isinstance(v, list):
        return [unwrap(x) for x in v]
    return v


def records(b: bytes) -> Dict[str, Any]:
    """Containers of a game on top of GVAS (REANIMAL SaveSystem: an empty root "None", then records of FString name,
    int32 size, u8 flag and a list of properties). Finds such records and reads each of them."""
    if b[:4] != b"GVAS":
        raise ValueError("not GVAS")
    head = read(b)
    r = Reader(b, head["header"].get("ue5", 0))
    out: Dict[str, Any] = {}
    for m in _RECORD_RE.finditer(b):
        nlen = _I32(m.group(1), 0)[0]
        if nlen != len(m.group(2)) + 1:
            continue
        size = _I32(m.group(3), 0)[0]
        if not 0 < size < len(b) - m.end() + 1:
            continue
        r.p = m.end()
        try:
            props = r.props(m.end() + size)
        except BudgetError:
            raise
        except Exception:
            continue
        if props:
            out[m.group(2).decode("ascii")] = props
    return out
