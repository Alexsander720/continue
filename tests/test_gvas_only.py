"""Tests for gvas.py bulk primitive arrays, nested `only=` property skipping, and bounds safety."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
from ddsaves import gvas  # noqa: E402


def _fstr(s: str) -> bytes:
    b = s.encode("utf-8") + b"\x00"
    return struct.pack("<i", len(b)) + b


def _tag_ue4(name: str, ty: str, payload: bytes, extra: bytes = b"") -> bytes:
    return (
        _fstr(name)
        + _fstr(ty)
        + struct.pack("<ii", len(payload), 0)
        + extra
        + b"\x00"
        + payload
    )


def _build_ue4_gvas(props_bytes: bytes, cls: str = "/Script/Test.Save") -> bytes:
    hdr = b"GVAS" + struct.pack("<ii", 2, 522) + struct.pack("<HHH", 4, 27, 2) + struct.pack("<i", 0)
    hdr += _fstr("++UE4+Test") + struct.pack("<ii", 3, 0) + _fstr(cls)
    return hdr + props_bytes + _fstr("None")


class GvasOptimizationTests(unittest.TestCase):
    def test_bulk_primitive_arrays_and_nested_only_filter(self):
        byte_arr = struct.pack("<i", 5) + bytes([10, 20, 30, 40, 255])
        bool_arr = struct.pack("<i", 4) + bytes([0, 1, 1, 0])
        int_arr = struct.pack("<i3i", 3, -7, 0, 999)
        float_arr = struct.pack("<i2f", 2, 1.5, -2.25)

        nested_keep = _tag_ue4("KeepMe_0", "IntProperty", struct.pack("<i", 42))
        nested_skip = _tag_ue4("HugeUnused", "ArrayProperty", byte_arr, _fstr("ByteProperty"))
        struct_payload = nested_keep + nested_skip + _fstr("None")

        body = (
            _tag_ue4("Bytes", "ArrayProperty", byte_arr, _fstr("ByteProperty"))
            + _tag_ue4("Flags", "ArrayProperty", bool_arr, _fstr("BoolProperty"))
            + _tag_ue4("Ints", "ArrayProperty", int_arr, _fstr("IntProperty"))
            + _tag_ue4("Floats", "ArrayProperty", float_arr, _fstr("FloatProperty"))
            + _tag_ue4("Outer_0", "StructProperty", struct_payload, _fstr("MyStruct") + b"\x00" * 16)
            + _tag_ue4("DroppedTop", "IntProperty", struct.pack("<i", 777))
        )
        raw = _build_ue4_gvas(body)

        full = gvas.read(raw)["props"]
        self.assertEqual(full["Bytes"], [10, 20, 30, 40, 255])
        self.assertEqual(full["Flags"], [False, True, True, False])
        self.assertEqual(full["Ints"], [-7, 0, 999])
        self.assertEqual(full["Floats"], [1.5, -2.25])
        self.assertEqual(full["Outer_0"]["KeepMe_0"], 42)
        self.assertEqual(full["Outer_0"]["HugeUnused"], [10, 20, 30, 40, 255])
        self.assertEqual(full["DroppedTop"], 777)

        # Nested `only=` dict matches both unwrapped names (`Outer` -> `Outer_0`, `KeepMe` -> `KeepMe_0`)
        filtered = gvas.read(raw, only={"Bytes": None, "Outer": frozenset({"KeepMe"})})["props"]
        self.assertEqual(set(filtered.keys()), {"Bytes", "Outer_0"})
        self.assertEqual(filtered["Bytes"], [10, 20, 30, 40, 255])
        self.assertEqual(filtered["Outer_0"], {"KeepMe_0": 42})

        # Flat `only=` frozenset skips DroppedTop cleanly
        flat = gvas.read(raw, only=frozenset({"Ints", "Floats"}))["props"]
        self.assertEqual(flat, {"Ints": [-7, 0, 999], "Floats": [1.5, -2.25]})

        # unwrap() strips _0 and _12_GUID suffixes identically
        unwrapped = gvas.unwrap({"Outer_0": {"KeepMe_12_0123456789ABCDEF0123456789ABCDEF": 42, "Plain": 1}})
        self.assertEqual(unwrapped, {"Outer": {"KeepMe": 42, "Plain": 1}})

    def test_only_skip_rejects_truncated_skipped_property(self):
        # Declare DroppedTop with size=99999 exceeding buffer; skipping must raise ValueError cleanly
        bad_tag = _fstr("DroppedTop") + _fstr("IntProperty") + struct.pack("<ii", 99999, 0) + b"\x00"
        raw = _build_ue4_gvas(bad_tag)
        with self.assertRaises(ValueError):
            gvas.read(raw, only=frozenset({"KeepOther"}))

    def test_bulk_array_rejects_oversized_int_count(self):
        # n=1000 fits len(b)-p check for 1-byte items only if buffer >= 1000, but 4-byte ints need 4000 bytes
        fake_int_arr = struct.pack("<i", 500) + b"\x00" * 600
        body = _tag_ue4("Ints", "ArrayProperty", fake_int_arr, _fstr("IntProperty"))
        raw = _build_ue4_gvas(body)
        # props() catches per-property ValueError and returns None cleanly without crashing
        out = gvas.read(raw)["props"]
        self.assertIsNone(out["Ints"])


if __name__ == "__main__":
    unittest.main()
