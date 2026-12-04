"""Unit and optional stage tests for Balatro (2379780) save reader."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves.balatro import decode_jkr, parse_lua, read

STAGES_DIR = Path(__file__).resolve().parent / "stages"


def _pack(raw: bytes) -> bytes:
    enc = zlib.compressobj(wbits=-15)
    return enc.compress(raw) + enc.flush()


SAMPLE_PROFILE = (
    b'return {["name"]="REDACTED",["career_stats"]={["c_wins"]=7,["c_rounds"]=210},'
    b'["high_scores"]={["furthest_ante"]={["amt"]=12}}}'
)
SAMPLE_META = b'return {["discovered"]={["j_joker"]=true,["j_greedy_joker"]=true,["c_fool"]=false}}'


class BalatroReaderTests(unittest.TestCase):
    def test_synthetic_profile_and_meta_across_7_languages(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            slot = root / "2"
            slot.mkdir()
            (root / "settings.jkr").write_bytes(_pack(b"return {profile=2}"))
            (slot / "profile.jkr").write_bytes(_pack(SAMPLE_PROFILE))
            (slot / "meta.jkr").write_bytes(_pack(SAMPLE_META))
            for code in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"):
                card = read(root, language=code)
                self.assertEqual(card["progress"], {"wins": 7, "furthest_ante": 12, "rounds": 210, "discovered": 2})
                self.assertEqual([f["id"] for f in card["facts"]], ["wins", "ante", "rounds", "discovered"])
                self.assertEqual([f["value"] for f in card["facts"]], ["7", "12", "210", "2"])
                self.assertNotIn("REDACTED", str(card))

    def test_lua_security_guards_reject_code_and_corrupt_streams(self) -> None:
        for bad in (
            b'return os.execute("x")',
            b"return {a=function() end}",
            b"return {a=1+2}",
            b"return {a=1,a=2}",
            b"return {[true]=1}",
            b"return {a=1e999}",
            b"return {} extra",
        ):
            with self.assertRaises(ValueError):
                parse_lua(bad)
        with self.assertRaises(ValueError):
            decode_jkr(zlib.compress(SAMPLE_PROFILE))  # non-raw zlib wrapper rejected

    def test_missing_or_ambiguous_profile_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(read(root)["facts"], [])
            for s in ("1", "2"):
                (root / s).mkdir()
                (root / s / "profile.jkr").write_bytes(_pack(SAMPLE_PROFILE))
            self.assertEqual(read(root)["facts"], [])  # ambiguous without settings.jkr

    def test_appdata_and_proton_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            roaming = Path(td) / "Balatro/1"
            roaming.mkdir(parents=True)
            (roaming / "profile.jkr").write_bytes(_pack(SAMPLE_PROFILE))
            with mock.patch.dict("os.environ", {"APPDATA": td}), mock.patch("ddsaves.balatro.proton_user", return_value=[]):
                self.assertEqual(read()["progress"]["wins"], 7)

    @unittest.skipUnless((STAGES_DIR / "stage_01/1/profile.jkr").is_file(), "gitignored stages absent")
    def test_real_sequential_stages(self) -> None:
        c1 = read(STAGES_DIR / "stage_01")
        c2 = read(STAGES_DIR / "stage_02")
        c3 = read(STAGES_DIR / "stage_03")
        self.assertEqual([c1["progress"]["wins"], c2["progress"]["wins"], c3["progress"]["wins"]], [3, 4, 4])
        self.assertEqual([c1["progress"]["rounds"], c2["progress"]["rounds"], c3["progress"]["rounds"]], [389, 414, 434])
        self.assertEqual([c1["progress"]["discovered"], c2["progress"]["discovered"], c3["progress"]["discovered"]], [276, 283, 286])


if __name__ == "__main__":
    unittest.main()
