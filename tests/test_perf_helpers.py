"""Regression and security tests for ddsaves _common.read_bytes, table() cache, msgpack_unpack, and _nrbf."""
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

from ddsaves import _common, _nrbf, nine_sols


class CommonPerfHelpersTests(unittest.TestCase):
    def test_read_bytes_small_and_chunked_and_limit(self):
        with tempfile.TemporaryDirectory(prefix="rb_t_") as td:
            p = Path(td) / "small.sav"
            p.write_bytes(b"hello world")
            self.assertEqual(_common.read_bytes(p), b"hello world")

            # >1 MiB exercises chunked loop
            big_payload = b"A" * (1_200_000)
            p2 = Path(td) / "big.sav"
            p2.write_bytes(big_payload)
            self.assertEqual(_common.read_bytes(p2), big_payload)

            # Enforces MAX_SAVE_BYTES cap
            orig_max = _common.MAX_SAVE_BYTES
            try:
                _common.MAX_SAVE_BYTES = 100
                with self.assertRaises(ValueError):
                    _common.read_bytes(p2)
            finally:
                _common.MAX_SAVE_BYTES = orig_max

    def test_table_cache_hit_and_mtime_invalidation(self):
        with tempfile.TemporaryDirectory(prefix="tbl_t_") as td:
            data_dir = Path(td)
            f = data_dir / "sample.json"
            f.write_text(json.dumps({"a": 1}), encoding="utf-8")
            with mock.patch.object(_common, "DATA", data_dir):
                first = _common.table("sample")
                second = _common.table("sample")
                self.assertIs(first, second)
                # Mutate file content & size -> cache invalidates automatically
                f.write_text(json.dumps({"a": 2, "b": 3}), encoding="utf-8")
                third = _common.table("sample")
                self.assertEqual(third, {"a": 2, "b": 3})
                self.assertIsNot(first, third)

    def test_msgpack_unpack_all_types_and_guards(self):
        # Map with 6 pairs covering fixint, negint, bool, nil, fixstr, str8, u16, u32, f64, array
        buf = bytearray([0x86])
        # "a": 42
        buf += bytes([0xA1]) + b"a" + bytes([42])
        # "b": -5
        buf += bytes([0xA1]) + b"b" + bytes([0xFB])
        # "c": [True, False, None]
        buf += bytes([0xA1]) + b"c" + bytes([0x93, 0xC3, 0xC2, 0xC0])
        # "d": uint16 500
        buf += bytes([0xA1]) + b"d" + bytes([0xCD]) + struct.pack(">H", 500)
        # "e": int32 -100000
        buf += bytes([0xA1]) + b"e" + bytes([0xD2]) + struct.pack(">i", -100000)
        # "f": float64 3.5 + str8
        buf += bytes([0xA1]) + b"f" + bytes([0xCB]) + struct.pack(">d", 3.5)

        out = _common.msgpack_unpack(bytes(buf))
        self.assertEqual(out, {"a": 42, "b": -5, "c": [True, False, None], "d": 500, "e": -100000, "f": 3.5})

        # Truncated and unknown tag raise ValueError
        with self.assertRaises(ValueError):
            _common.msgpack_unpack(b"\xda\x00\x10abc")
        with self.assertRaises(ValueError):
            _common.msgpack_unpack(b"\xc1")

    def test_nine_sols_count_exact_hex32_match(self):
        good_a = "0123456789abcdef0123456789abcdefJadeData"
        good_b = "fedcba9876543210fedcba9876543210JadeData"
        bad_upper = "0123456789ABCDEF0123456789abcdefJadeData"
        bad_short = "0123456789abcdefJadeData"
        bad_suffix = "0123456789abcdef0123456789abcdefJadeDataExtra"
        flags = {
            good_a: {"acquired": True},
            good_b: {"acquired": False},
            bad_upper: {"acquired": True},
            bad_short: {"acquired": True},
            bad_suffix: {"acquired": True},
        }
        self.assertEqual(nine_sols.count(flags, "JadeData", "acquired"), (1, 2))
        counts, jades_eq, map_log, seal_col = nine_sols._scan_flags({
            **flags,
            good_a: {"acquired": True, "equipped": True},
            "abcGameLevelMapLog": {"v": 1},
            "xyzItemDataCollection": {"s": 2},
        })
        self.assertEqual(tuple(counts["jades"]), (1, 2))
        self.assertEqual(jades_eq, 1)
        self.assertEqual(map_log, {"abcGameLevelMapLog": {"v": 1}})
        self.assertEqual(seal_col, {"xyzItemDataCollection": {"s": 2}})

    def test_nrbf_truncated_rejected_and_bulk_primitive_array(self):
        with self.assertRaises(ValueError):
            _nrbf.decode(b"NotBinary")
        with self.assertRaises(ValueError):
            _nrbf.Reader(b"\x00\x01\x02").record()
        # typ=15 ArraySinglePrimitive: oid=1, len=4, prim=8 (int32), [10, -20, 30, 40]
        raw = bytes([15]) + struct.pack("<iiB4i", 1, 4, 8, 10, -20, 30, 40)
        r = _nrbf.Reader(raw)
        self.assertEqual(r.record(), [10, -20, 30, 40])
        # typ=15 ArraySinglePrimitive bytes (prim=2)
        raw_b = bytes([15]) + struct.pack("<iiB", 2, 3, 2) + b"\x01\x02\xff"
        self.assertEqual(_nrbf.Reader(raw_b).record(), [1, 2, 255])
        # Cycle resolution stays bounded
        cyc = _nrbf.Reader(b"")
        cyc.objects[1] = {"self": {"__ref__": 1}, "val": 7}
        self.assertEqual(cyc.resolve({"__ref__": 1}), {"self": {"__cycle__": 1}, "val": 7})

    def test_read_bytes_error_never_leaks_filesystem_path(self):
        with tempfile.TemporaryDirectory(prefix="PRIVATE_USER_DIR_") as td:
            p = Path(td) / "secret_save.sav"
            p.write_bytes(b"X" * 256)
            orig_max = _common.MAX_SAVE_BYTES
            try:
                _common.MAX_SAVE_BYTES = 10
                with self.assertRaises(ValueError) as ctx:
                    _common.read_bytes(p)
                self.assertNotIn("PRIVATE_USER_DIR_", str(ctx.exception))
                self.assertNotIn("secret_save.sav", str(ctx.exception))
            finally:
                _common.MAX_SAVE_BYTES = orig_max

    def test_hogwarts_oodle_bounds_and_no_path_leak(self):
        try:
            from ddsaves import _ag_hogwarts_legacy_reader as hl_ag
        except ImportError:
            self.skipTest("pyooz not installed on this platform")
        with tempfile.TemporaryDirectory(prefix="HL_SECRET_DIR_") as td:
            # 1. Missing chunks error must never leak filesystem path
            bad = Path(td) / "empty.sav"
            bad.write_bytes(b"not a hogwarts save")
            with self.assertRaises(ValueError) as ctx:
                hl_ag.decompress_gvas_sqlite(bad)
            self.assertNotIn("HL_SECRET_DIR_", str(ctx.exception))

            # 2. Crafted Oodle bomb (u_sz = 1 GiB) rejected BEFORE ooz.decompress
            bomb = Path(td) / "bomb.sav"
            hdr = hl_ag.CHUNK_MAGIC + b"\x00\x00\x00\x00" + struct.pack("<QQQ", 0, 16, 1024 ** 3)
            hdr += struct.pack("<QQ", 16, 1024 ** 3) + (b"\x00" * 16)
            bomb.write_bytes(hdr)
            with self.assertRaises(ValueError) as ctx2:
                hl_ag.decompress_gvas_sqlite(bomb)
            self.assertIn("limit", str(ctx2.exception).lower())

            # 3. Corrupt Oodle payload converts RuntimeError -> clean ValueError
            corrupt = Path(td) / "corrupt.sav"
            hdr2 = hl_ag.CHUNK_MAGIC + b"\x00\x00\x00\x00" + struct.pack("<QQQ", 0, 16, 64)
            hdr2 += struct.pack("<QQ", 16, 64) + bytes(range(16))
            corrupt.write_bytes(hdr2)
            with self.assertRaises(ValueError) as ctx3:
                hl_ag.decompress_gvas_sqlite(corrupt)
            self.assertNotIn("HL_SECRET_DIR_", str(ctx3.exception))

    def test_stat_is_link_rejects_symlinks_junctions_but_allows_onedrive_cloud(self):
        import stat
        import types
        # Real symlink mode -> rejected
        self.assertTrue(_common._stat_is_link(types.SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_reparse_tag=0)))
        # NTFS junction mount point -> rejected
        self.assertTrue(_common._stat_is_link(types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_reparse_tag=0xA0000003)))
        # NTFS symlink tag -> rejected
        self.assertTrue(_common._stat_is_link(types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_reparse_tag=0xA000000C)))
        # Windows OneDrive Files On-Demand cloud placeholder -> allowed
        self.assertFalse(_common._stat_is_link(types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_reparse_tag=0x9000101A, st_file_attributes=0x400)))
        # Legacy synthetic mock without st_reparse_tag -> still rejected
        self.assertTrue(_common._stat_is_link(types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400)))

    def test_engines_linked_and_common_is_unsafe_path(self):
        import stat
        import types
        from ddsaves import _engines

        self.assertFalse(_engines._linked(types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_reparse_tag=0x9000101A, st_file_attributes=0x400)))
        self.assertTrue(_engines._linked(types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_reparse_tag=0xA0000003, st_file_attributes=0x400)))
        self.assertTrue(_engines._linked(types.SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400)))

        with tempfile.TemporaryDirectory(prefix="unsafe_t_") as td:
            regular = Path(td) / "save.dat"
            regular.write_bytes(b"ok")
            self.assertFalse(_common.is_unsafe_path(regular))
            self.assertTrue(_common.is_unsafe_path(Path(td) / ".." / "save.dat"))

    def test_discovery_ttl_cache_invalidates_on_env_change(self):
        with tempfile.TemporaryDirectory(prefix="disc_t_") as td:
            home_a = Path(td) / "home_a"
            home_b = Path(td) / "home_b"
            (home_a / "Documents").mkdir(parents=True)
            (home_b / "Documents").mkdir(parents=True)
            orig_docs_cache = _common._DOCS_CACHE
            try:
                _common._DOCS_CACHE = None
                with mock.patch.dict(os.environ, {"USERPROFILE": str(home_a)}, clear=False):
                    first = _common.documents_dirs()
                    second = _common.documents_dirs()
                    self.assertIn(home_a / "Documents", first)
                    self.assertEqual(second, first)
                    self.assertIsNot(first, second)  # returned copy protects cache
                    self.assertIsNotNone(_common._DOCS_CACHE)
                with mock.patch.dict(os.environ, {"USERPROFILE": str(home_b)}, clear=False):
                    third = _common.documents_dirs()
                    self.assertIn(home_b / "Documents", third)
                    self.assertNotIn(home_a / "Documents", third)
            finally:
                _common._DOCS_CACHE = orig_docs_cache


if __name__ == "__main__":
    unittest.main()
