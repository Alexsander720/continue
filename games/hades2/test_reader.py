"""Synthetic format, safety and real sequential proof tests for Hades II (1145350)."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from ddsaves import hades2 as reader

HERE = Path(__file__).parent
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")


def fixture(
    location: bytes = b"Location_Home",
    *,
    ts: int = 1772342177,
    runs: int = 15,
    fear: int = 2,
    arcana: int = 26,
    kudos: int = 1833,
    keys: tuple[bytes, ...] = (b"VanillaState", b"WeaponSprint", b"WeaponStaffSwing"),
) -> bytes:
    out = bytearray(b"SGB1")
    out += struct.pack("<IIQI", 0, 18, ts, len(location))
    out += location
    out += struct.pack("<IIIIIBBI", runs, 0, fear, arcana, kudos, 0, 0, len(keys))
    for k in keys:
        out += struct.pack("<I", len(k)) + k
    return bytes(out)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "Profile1.sav"

    def read(self, raw: bytes, **kw):
        self.path.write_bytes(raw)
        return reader.read(self.path, **kw)

    def test_golden_and_private_text(self):
        card = self.read(fixture(), language="en")
        self.assertEqual(
            card["progress"],
            {"runs": 15, "arcana": 26, "fear": 2, "kudos": 1833, "weapon_id": "Staff"},
        )
        self.assertEqual(card["place"], "The Crossroads")
        self.assertEqual(len(card["facts"]), 5)
        self.assertEqual([f["id"] for f in card["facts"]], ["runs", "weapon", "arcana", "fear", "kudos"])
        self.assertNotIn("play_seconds", [f["id"] for f in card["facts"]])
        self.assertEqual(card["facts"][1]["value"], "The Witch's Staff")
        self.assertEqual(card["facts"][4]["value"], "1,833")
        self.assertNotIn("PRIVATE", json.dumps(card))
        self.assertEqual(
            card["fact_sources"],
            {"runs": "runs", "weapon": "weapon_id", "arcana": "arcana", "fear": "fear", "kudos": "kudos"},
        )

    def test_seven_official_languages_including_ukrainian(self):
        for code in LANGUAGES:
            card = self.read(fixture(b"Location_Home"), language=code)
            self.assertEqual(len(card["facts"]), 5)
            self.assertTrue(card["place"])
            if code not in ("ru", "uk"):
                for fact in card["facts"]:
                    self.assertNotRegex(fact["label"], r"[\u0400-\u052f]")
        uk_card = self.read(fixture(b"Location_Home"), language="uk")
        ru_card = self.read(fixture(b"Location_Home"), language="ru")
        en_card = self.read(fixture(b"Location_Home"), language="en")
        self.assertEqual(uk_card["place"], "Роздоріжжя")
        self.assertNotEqual(uk_card["place"], en_card["place"])
        self.assertNotEqual(uk_card["place"], ru_card["place"])
        self.assertEqual(uk_card["facts"][1]["value"], "Відьомський посох")

    def test_temp_vs_main_timestamp_precedence(self):
        folder = Path(self.temp.name) / "Saves"
        folder.mkdir()
        (folder / "Profile1.sav").write_bytes(
            fixture(b"Location_Home", ts=1000, runs=14, keys=(b"WeaponStaffSwing",))
        )
        (folder / "Profile1_Temp.sav").write_bytes(
            fixture(b"Location_BiomeG", ts=2000, runs=15, keys=(b"WeaponAxe",))
        )
        card = reader.read(folder, language="en")
        self.assertEqual(card["place"], "Oceanus")
        self.assertEqual(card["progress"]["runs"], 15)
        self.assertEqual(card["progress"]["weapon_id"], "Axe")

        # When Crossroads save has higher SGB1 timestamp, it wins over older _Temp
        (folder / "Profile1.sav").write_bytes(
            fixture(b"Location_Home", ts=3000, runs=16, keys=(b"WeaponSuit",))
        )
        card2 = reader.read(folder, language="en")
        self.assertEqual(card2["place"], "The Crossroads")
        self.assertEqual(card2["progress"]["runs"], 16)
        self.assertEqual(card2["progress"]["weapon_id"], "Suit")

    def test_symlink_file_and_parent(self):
        self.path.write_bytes(fixture())
        link = self.path.parent / "linked.sav"
        try:
            link.symlink_to(self.path)
        except OSError:
            self.skipTest("symlink privilege unavailable")
        self.assertEqual(reader.read(link)["facts"], [])
        link.unlink()
        dir_link = self.path.parent / "linked_dir"
        dir_link.symlink_to(self.path.parent, target_is_directory=True)
        self.assertEqual(reader.read(dir_link / self.path.name)["facts"], [])

    @unittest.skipUnless((HERE / "stages/stage_01_runs4/Profile1.sav").is_file(), "local public saves absent")
    def test_real_stages_and_hashes(self):
        config = json.loads((HERE / "stages.json").read_text(encoding="utf-8"))
        expected = [
            ("The Crossroads", 4, "Staff", 12, 0, 0),
            ("Oceanus", 15, "Axe", 18, 0, 0),
            ("The Fields", 27, "Dagger", 26, 0, 0),
            ("The Crossroads", 35, "Axe", 28, 1, 0),
            ("The Crossroads", 44, "Axe", 29, 0, 1833),
            ("Ephyra", 74, "Suit", 30, 5, 2646),
            ("Ephyra", 88, "Axe", 30, 5, 2646),
        ]
        self.assertEqual(len(config["stages"]), len(expected))
        for row, exp in zip(config["stages"], expected):
            folder = HERE / row["path"]
            for name, digest in row["sha256"].items():
                self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), digest)
            card = reader.read(folder, language="en")
            got = (
                card["place"],
                card["progress"]["runs"],
                card["progress"]["weapon_id"],
                card["progress"]["arcana"],
                card["progress"]["fear"],
                card["progress"]["kudos"],
            )
            self.assertEqual(got, exp)

    def test_every_header_truncation_and_invalid_header(self):
        raw = fixture()
        bad = [raw[:n] for n in range(len(raw))]
        bad += [
            b"BAD!" + raw[4:],
            raw[:8] + struct.pack("<I", 16) + raw[12:],
            raw[:20] + struct.pack("<I", 257) + raw[24:],
            fixture(b"\xff"),
            fixture(keys=(b"\xff\xfe",)),
        ]
        for payload in bad:
            self.assertEqual(self.read(payload)["facts"], [])

    def test_prefix_only(self):
        self.path.write_bytes(fixture() + b"x" * 600_000)
        original = os.read
        requests = []

        def capture(fd, n):
            requests.append(n)
            return original(fd, n)

        with patch("os.read", side_effect=capture):
            self.assertTrue(reader.read(self.path)["facts"])
        self.assertLessEqual(sum(requests), 16384)

    def test_unknown_place_and_absent_weapon_not_exposed(self):
        card = self.read(fixture(b"PRIVATE_ROOM", keys=(b"VanillaState", b"WeaponBlink")))
        self.assertIsNone(card["place"])
        self.assertNotIn("place", card["proven"])
        self.assertNotIn("weapon_id", card["proven"])
        self.assertEqual([f["id"] for f in card["facts"]], ["runs", "arcana", "fear", "kudos"])

    def test_discovery(self):
        home = self.path.parent
        for sub in ("Saved Games/Hades II", "Saved Games/Hades II/Saves"):
            folder = home / sub
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / "Profile1.sav"
            target.write_bytes(fixture(runs=42))
            (folder / "Profile1.sav.bak1").write_bytes(fixture(runs=99))
            with patch.dict(os.environ, {"USERPROFILE": str(home)}), patch.object(reader, "proton_user", return_value=[]):
                self.assertEqual(reader.read()["progress"]["runs"], 42)
            with patch.dict(os.environ, {"USERPROFILE": str(home / "absent")}), patch.object(reader, "proton_user", return_value=[home]):
                self.assertEqual(reader.read()["progress"]["runs"], 42)
            target.unlink()

    def test_source_save_unchanged(self):
        raw = fixture()
        self.path.write_bytes(raw)
        reader.read(self.path)
        self.assertEqual(self.path.read_bytes(), raw)

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_windows_junction_parent_rejected(self):
        import _winapi

        target = self.path.parent / "target"
        target.mkdir()
        (target / self.path.name).write_bytes(fixture())
        link = self.path.parent / "junction"
        _winapi.CreateJunction(str(target), str(link))
        self.addCleanup(link.rmdir)
        self.assertEqual(reader.read(link / self.path.name)["facts"], [])
        self.assertEqual(reader.read(link)["facts"], [])

    def test_runtime_table_regenerates_from_local_sjson(self):
        import tables

        root = self.path.parent / "game"
        keys = set(tables.LOCATIONS) | set(tables.WEAPONS.values()) | set(tables.LABELS.values())
        for _code, suffix in tables.SOURCES.items():
            path = root / f"Content/Game/Text/{suffix}/HelpText.{suffix}.sjson"
            path.parent.mkdir(parents=True)
            body = "".join(f'{{ Id = "{key}" DisplayName = "SYNTHETIC" }}' for key in sorted(keys))
            path.write_text(f"Texts = [ /* comment */ {body} ]", encoding="utf-8")
        data = tables.subset(tables.extract(root))
        self.assertEqual(set(data["locations"]), set(tables.LOCATIONS))
        self.assertEqual(set(data["weapons"]), set(tables.WEAPONS))
        self.assertEqual(data["_source"]["fallbacks"], {})
        self.assertEqual(len(data["_source"]["files"]), 7)
        destination = self.path.parent / "runtime.json"
        tables.write_runtime(data, destination, root)
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), data)
        with self.assertRaises(ValueError):
            tables.write_runtime(data, root / "forbidden.json", root)
