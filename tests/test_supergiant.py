"""What the readers of Hades and Hades II share: the save, the choice of the file, the list of the Fates."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugin/py_modules"), str(ROOT / "tests")]

from ddsaves import _supergiant  # noqa: E402
from ddsaves._engines import SaveFormatError  # noqa: E402
from supergiant_saves import lua, save  # noqa: E402

STATE = {"GameState": {"TimesCleared": 3, "Name": "Zagreus", "Empty": {}, "Nothing": None, "Done": True, "Part": 0.5, "Row": ["a", "b"]},
         "Useless": {"Deep": {"Deeper": 1}}}


class Load(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Profile1.sav"

    def load(self, raw, wanted=("GameState",)):
        self.path.write_bytes(raw)
        return _supergiant.load(self.path, 16, 3, wanted)

    def test_header_and_state(self):
        got = self.load(save(16, "Location_Elysium", (30, 8463, 2), STATE, equipped=("SwordWeapon", "x"), room="C_Combat01", then="C_Boss01"))
        self.assertEqual((got["location"], got["counters"], got["equipped"], got["room"]),
                         ("Location_Elysium", (30, 8463, 2), ["SwordWeapon", "x"], "C_Combat01"))
        self.assertEqual(got["state"], {"GameState": {**STATE["GameState"], "Row": {1: "a", 2: "b"}}})
        self.assertIsInstance(got["state"]["GameState"]["TimesCleared"], int)

    def test_a_state_of_a_new_version_leaves_the_header(self):
        for block in (b"", b"\x10?", b"\xf0\xff", lua(STATE), save(16, "x", (), STATE)):
            got = self.load(save(16, "Location_Home", (1, 2, 3), block))
            self.assertEqual((got["location"], got["state"]), ("Location_Home", {}))

    def test_a_broken_header_is_refused(self):
        whole = save(16, "Location_Home", (1, 2, 3), {})
        for raw in (b"", whole[:40], b"SGB2" + whole[4:], save(18, "Location_Home", (1, 2, 3), {}), save(16, "", (1, 2, 3), {}),
                    save(16, "L" * 300, (1, 2, 3), {}), save(16, b"\xff", (1, 2, 3), {}), save(16, "L", (1, 2, 3), {}, flags=(2, 0)),
                    save(16, "L", (1, 2, 3), {}, equipped=["x"] * 600)):
            with self.subTest(raw=raw[:24]), self.assertRaises(SaveFormatError):
                self.load(raw)

    def test_depth_and_number_of_values_are_bounded(self):
        deep = 1
        for _ in range(100):
            deep = {"x": deep}
        self.assertEqual(self.load(save(16, "L", (1, 2, 3), deep))["state"], {})
        with patch.object(_supergiant, "MAX_VALUES", 10):
            self.assertEqual(self.load(save(16, "L", (1, 2, 3), STATE))["state"], {})


class Find(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.saves = self.home / "Saved Games/Hades"
        self.saves.mkdir(parents=True)

    def write(self, name, written, version=16):
        (self.saves / name).write_bytes(save(version, "Location_Home", (1, 2, 3), {}, written=written))

    def find(self, path=None):
        with patch.dict(os.environ, {"USERPROFILE": str(self.home)}), patch.object(_supergiant, "proton_user", return_value=[]):
            found = _supergiant.find(path, 1145360, "Hades", 16)
        return found and found.name

    def test_the_save_written_last_wins(self):
        self.assertIsNone(self.find())
        self.write("Profile1.sav", 5)
        self.write("Profile1_Temp.sav", 9)
        self.write("Profile2.sav", 7)
        self.assertEqual(self.find(), "Profile1_Temp.sav")
        self.write("Profile2.sav", 10)          # the run is over, the player is at home again
        self.assertEqual(self.find(), "Profile2.sav")
        self.assertEqual(self.find(self.saves), "Profile2.sav")
        self.assertEqual(self.find(self.saves / "Profile1.sav"), "Profile1.sav")

    def test_other_files_are_not_saves_of_the_player(self):
        for name in ("Profile1.sav.bak1", "Profile1_Temp.sav.bak", "ProfileX.sav", "Profile1_Old.sav", "profile1.txt"):
            self.write(name, 99)
        self.write("Profile3.sav", 99, version=18)
        (self.saves / "Profile4.sav").write_bytes(b"SGB1")
        self.assertIsNone(self.find())
        self.assertIsNone(self.find(self.saves / "profile1.txt"))

    def test_proton(self):
        self.write("Profile1.sav", 5)
        with patch.dict(os.environ, {"USERPROFILE": str(self.home / "none")}), patch.object(_supergiant, "proton_user", return_value=[self.home]):
            self.assertEqual(_supergiant.find(None, 1145360, "Hades", 16), self.saves / "Profile1.sav")

    def test_links_are_not_followed(self):
        self.write("Profile1.sav", 5)
        link = self.home / "link"
        try:
            link.symlink_to(self.saves, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            import _winapi
            _winapi.CreateJunction(str(self.saves), str(link))
            self.addCleanup(link.rmdir)
        self.assertIsNone(self.find(link))
        self.assertIsNone(self.find(link / "Profile1.sav"))


class Fates(unittest.TestCase):
    ROWS = [
        {"ids": ["A", "A_B"], "name": "a", "needs": [[["GameState.Traits", ["x", "y", "z"]]]]},
        {"ids": ["B"], "name": "b", "needs": [[["GameState.Kills", {"rat": 1, "fly": 5}], ["GameState.Clears", 10]]]},
        {"ids": ["C"], "name": "c", "needs": [[["GameState.Bought", 37, 7]]]},
        {"ids": ["D"], "name": "d", "needs": [[["GameState.Traits", ["p", "q"]]], [["GameState.Traits", ["x", "y"], 1]]]},
    ]

    def fates(self, status, **state):
        return _supergiant.prophecies({"GameState": {"QuestStatus": status, **state}}, self.ROWS)

    def test_every_kind_of_condition(self):
        state = {"GameState": {"Traits": {"x": 2, "y": 0}, "Kills": {"rat": 3, "fly": 4}, "Clears": 12, "Bought": {n: True for n in range(17)}}}
        self.assertEqual([_supergiant.fulfilment(state, row["needs"]) for row in self.ROWS], [(1, 3), (2, 3), (10, 30), (1, 1)])
        self.assertEqual([_supergiant.fulfilment({}, row["needs"])[0] for row in self.ROWS], [0, 0, 0, 0])

    def test_what_comes_next(self):
        self.assertEqual(self.fates({}), (0, None))
        self.assertEqual(self.fates({"B": "Unlocked", "C": "Unlocked"}), (0, ("open", "b")))
        self.assertEqual(self.fates({"B": "Unlocked", "A": "Unlocked"}, Traits={"x": 1}), (0, ("closest", "a", 1, 3)))
        self.assertEqual(self.fates({"B": "CashedOut", "C": "Complete", "A": "Unlocked"}, Traits={"x": 1}), (2, ("reward", "c")))

    def test_variants_of_one_prophecy_count_once(self):
        self.assertEqual(self.fates({"A_B": "CashedOut"}), (1, None))
        self.assertEqual(self.fates({"A": "Unlocked", "A_B": "CashedOut"}), (1, None))

    def test_of_equals_the_first_in_the_list_is_named(self):
        self.assertEqual(self.fates({"A": "Unlocked", "B": "Unlocked"}, Traits={"x": 1}, Kills={"rat": 1})[1][1], "a")

    def test_what_to_do_is_said_until_something_is_done(self):
        rows = [{**self.ROWS[0], "what": "do it"}]
        for state, following in (({}, ("open", "do it")), ({"Traits": {"x": 1}}, ("closest", "a", 1, 3))):
            state = {"GameState": {"QuestStatus": {"A": "Unlocked"}, **state}}
            self.assertEqual(_supergiant.prophecies(state, rows), (0, following))

    def test_the_line_of_the_card(self):
        word = {kind: {"en": kind + ": {name}"} for kind in ("open", "reward", "closest")} | {"steps": {"en": "{line}, {done} of {all}"}}
        name = {"en": "The Three"}
        for following, line in ((None, None), (("open", name), "open: The Three"), (("reward", name), "reward: The Three"),
                                (("closest", name, 1200, 3000), "closest: The Three, 1,200 of 3,000"), (("closest", name, 1, 1), "closest: The Three")):
            with self.subTest(line=line), patch.dict(os.environ, CONTINUE_LANG="en"):
                self.assertEqual(_supergiant.prophecy(word, following), line)


class Values(unittest.TestCase):
    def test_a_part_that_is_not_there(self):
        state = {"GameState": {"Resources": {"Money": 3, "Broken": "x"}}}
        self.assertEqual(_supergiant.part(state, "GameState.Resources"), {"Money": 3, "Broken": "x"})
        for path in ("GameState.Resources.Money", "GameState.Other.Deep", "CurrentRun"):
            self.assertEqual(_supergiant.part(state, path), {})
        self.assertEqual([_supergiant.number(_supergiant.reach(state, "GameState.Resources." + key)) for key in ("Money", "Broken", "None")], [3, 0, 0])

    def test_the_time_of_a_run(self):
        self.assertEqual([_supergiant.minutes(seconds) for seconds in (0, 9.9, 1104.6, 4205)], ["0:00", "0:09", "18:24", "70:05"])


if __name__ == "__main__":
    unittest.main()
