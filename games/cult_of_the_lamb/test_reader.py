"""Cult of the Lamb: worlds made here field by field, and the numbers checked in the game on real saves."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import cult_of_the_lamb as reader  # noqa: E402

TABLE = json.loads((ROOT / "plugin/py_modules/ddsaves/data/cult_of_the_lamb.json").read_text(encoding="utf-8"))
LISTS, KEYS = TABLE["lists"], TABLE["keys"]


def metadata(day=12, followers=3, seconds=3661.5, bishops=(False,) * 4, completion=0, woolhaven=0, woolhaven_on=False):
    """What `meta_N` holds, 31 values. The first one is the name of the cult."""
    row = ["synthetic", followers, 2, 1, day, 1, seconds] + [False] * 14 + [0] * 5 + [False] * 3 + ["synthetic", woolhaven_on]
    row[7:14:2] = bishops
    row[24:26] = completion, woolhaven
    return row


def pack(value):
    if value is None:
        return b"\xc0"
    if isinstance(value, bool):
        return b"\xc3" if value else b"\xc2"
    if isinstance(value, int):
        return b"\xd2" + struct.pack(">i", value)
    if isinstance(value, float):
        return b"\xca" + struct.pack(">f", value)
    if isinstance(value, str):
        b = value.encode()
        return b"\xdb" + struct.pack(">I", len(b)) + b
    if isinstance(value, bytes):
        return b"\xc6" + struct.pack(">I", len(value)) + value
    return b"\xdc" + struct.pack(">H", len(value)) + b"".join(map(pack, value))


def compressed(value):
    """MessagePack as one LZ4 block of literals, with the size in front the way the game writes it."""
    payload = pack(value)
    n = len(payload) - 15
    length = bytearray()
    while n >= 255:
        length.append(255)
        n -= 255
    length.append(n)
    block = b"\xf0" + length + payload
    sizes = pack(len(payload))
    return b"\x92\xc7" + bytes([len(sizes)]) + b"\x62" + sizes + pack(block)


def world(**fields):
    """What `slot_N` holds: a long row in which every field has a number of its own."""
    row = [None] * (max(KEYS.values()) + 1)
    for name, value in fields.items():
        row[KEYS[name]] = value
    return row


def quest(kind, *own, group="Objectives/GroupTitles/Quest", done=False, failed=False, id="1"):
    """One row of the quest list. The fields of a kind start at 16."""
    fields = [0, group, done, failed] + [None] * 8 + [id] + [None] * 3
    return [kind, fields + list(own)]


class CardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        language = os.environ.get("CONTINUE_LANG")
        self.addCleanup(lambda: os.environ.pop("CONTINUE_LANG", None) if language is None else os.environ.update(CONTINUE_LANG=language))
        os.environ["CONTINUE_LANG"] = "en"

    def card(self, meta=None, **fields):
        (self.folder / "meta_0.mp").write_bytes(compressed(meta or metadata()))
        (self.folder / "slot_0.mp").write_bytes(compressed(world(**fields)))
        return reader.read(self.folder)

    def counters(self, **fields):
        group = next(fact for fact in self.card(**fields)["facts"] if fact.get("groups"))["groups"][0]
        return {row["key"]: row["value"] for row in group["people"]}

    def sentence(self, *quests, **fields):
        card = self.card(Objectives=list(quests), **fields)
        return card["chapter"], card["objective"]

    def test_the_four_forms_of_a_save(self):
        value = metadata()
        self.assertEqual(reader.decode(pack(value), 65536), value)
        self.assertEqual(reader.decode(compressed(value), 65536), value)
        self.assertEqual(reader.decode(b'\xef\xbb\xbf{"Day": 12}', 65536), {"Day": 12})
        with self.assertRaises(ValueError):
            reader.decode(compressed(value), 64)

    def test_the_first_day(self):
        card = self.card(metadata(day=1, followers=0, seconds=30.0))
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Day 1", None, None))
        self.assertEqual([fact["id"] for fact in card["facts"]], ["followers", "collection"])

    def test_the_facts_and_their_order(self):
        card = self.card(metadata(completion=98, woolhaven=82, woolhaven_on=True, bishops=(True, True, False, False)))
        self.assertEqual([(fact["id"], fact.get("value")) for fact in card["facts"]],
                         [("completion", "98%"), ("woolhaven", "82%"), ("followers", "3"), ("play_seconds", "1 h 1 min"),
                          ("collection", None)])
        self.assertEqual(card["facts"][-1]["groups"][0]["people"][0]["value"], "2/4")
        self.assertNotIn("synthetic", json.dumps(card))

    def test_woolhaven_is_named_only_after_it_has_begun(self):
        self.assertNotIn("woolhaven", self.card(metadata(woolhaven=6))["progress"])

    def test_cards_of_two_players_count_once_one_of_them_was_found(self):
        alone, together = LISTS["tarot"][:3], LISTS["tarot"][:3] + [LISTS["tarot_coop_sign"]]
        self.assertEqual(self.counters(PlayerFoundTrinkets=alone)["tarot"], f"3/{len(LISTS['tarot'])}")
        self.assertEqual(self.counters(PlayerFoundTrinkets=together)["tarot"], f"4/{len(LISTS['tarot'] + LISTS['tarot_coop'])}")

    def test_the_expansion_makes_the_totals_larger(self):
        found = dict(PlayerFoundTrinkets=[], DoctrineUnlockedUpgrades=[], UnlockedClothing=[], UnlockedFleeces=[], LoreUnlocked=[],
                     PlayerFoundRelics=[], FollowerSkinsUnlocked=[])
        first, both = self.counters(**found), self.counters(**found, MAJOR_DLC=True, SeasonsActive=True)
        total = {key: (int(first[key].split("/")[1]), int(both[key].split("/")[1])) for key in both}
        self.assertEqual(total.pop("bishops"), (4, 4))
        self.assertEqual(total.pop("lore"), tuple(LISTS["lore"]))
        self.assertEqual(total.pop("relics"), (len(LISTS["relics"]),) * 2)
        for key, (small, large) in total.items():
            with self.subTest(key=key):
                self.assertLess(small, large)

    def test_a_hidden_form_is_counted_only_when_it_was_found(self):
        hidden = next(skin for skin, secret in LISTS["forms"] if secret)
        total = sum(not secret for _, secret in LISTS["forms"])
        self.assertEqual(self.counters(FollowerSkinsUnlocked=["Abomination"])["forms"], f"0/{total}")
        self.assertEqual(self.counters(FollowerSkinsUnlocked=[hidden])["forms"], f"1/{total + 1}")

    def test_either_of_two_kinds_of_a_fleece_is_enough(self):
        kinds = next(kinds for kinds in LISTS["fleeces_dlc"] if len(kinds) == 2)
        total = len(LISTS["fleeces"] + LISTS["fleeces_dlc"])
        for found in ([kinds[0]], [kinds[1]], kinds):
            self.assertEqual(self.counters(UnlockedFleeces=found, MAJOR_DLC=True)["fleeces"], f"1/{total}")

    def test_sentences(self):
        structure = next(iter(TABLE["structure"]))
        place, relic, item, meal, robe, fleece = (next(iter(TABLE[name])) for name in ("place", "relic", "item", "meal", "robe", "fleece"))
        en = {name: next(iter(TABLE[name].values()))["en"] for name in ("structure", "place", "relic", "item", "meal", "robe", "fleece")}
        weapon, (secret, real) = next(iter(TABLE["legendary"].items()))
        animal, ritual, unlock, child, cursed = (int(next(iter(TABLE["quest"][name]))) for name in ("animal", "ritual", "unlock", "children", "cursed"))
        for row, text in (
                (quest(0, int(place), int(relic)), f"Find {en['relic']} in {en['place']}"),
                (quest(4, int(structure), 1, 0, False), f"Build {en['structure']}"),
                (quest(4, int(structure), 3, 1, False), f"Build {en['structure']} (1/3)"),
                (quest(5, int(item), 1, 20, 5, 17, "", False), f"Collect {en['item']} (12/20)"),
                (quest(5, int(item), int(place), 20, -1, 45, "", False), f"Collect {en['item']} from {en['place']} (20/20)"),
                (quest(5, int(item), 1, 20, 5, 17, "", True), f"Collect {en['item']} (17/20)"),
                (quest(6, int(meal), 1, 0), f"Cook {en['meal']}"),
                (quest(7, int(robe)), f"Craft {en['robe']} at the Tailor"),
                (quest(8, 53, -1, -1, []), "Kill Leshy in Darkwood"),
                (quest(9, "NAMES/Ratau"), "Defeat Ratau at Knucklebones"),
                (quest(13, child), TABLE["quest"]["children"][str(child)]["en"]),
                (quest(15, 45.0), "Finish a race on a ranch animal in under 45 seconds"),
                (quest(16, 4, 10), "Fill the flower pots in Woolhaven 4/10"),
                (quest(17, animal, 4), TABLE["quest"]["animal"][str(animal)]["en"].replace("{level}", "IV")),
                (quest(18, "NAMES/Ratau", 1, 5, int(item), 99999), f"Give Ratau {en['item']} (1/5)"),
                (quest(18, "NAMES/Ratau", 1, 5, int(item), int(place)), f"Give Ratau {en['item']} in {en['place']} (1/5)"),
                (quest(20, int(weapon)), f"Complete a dungeon run with {secret['en']}"),
                (quest(22, ritual, -1, -1, 0), TABLE["quest"]["ritual"][str(ritual)]["en"]),
                (quest(23, 0, 0, 2, 6, "", False), "Build Decorations 2/6"),
                (quest(23, 0, 1, 2, 6, "", False), "Build Woolhaven - Town Decorations (2/6)"),
                (quest(24, cursed, 3, 1, "", -1, ""), TABLE["quest"]["cursed"][str(cursed)]["en"] + " (1/3)"),
                (quest(25, 1), "Return with more Followers"),
                (quest(25, 5), "Recruit 5 Followers (2/5)"),
                (quest(26, int(structure), 4, 3), f"Clean {en['structure']} (3/4)"),
                (quest(27), "Shoot 5 Enemies"),
                (quest(28, int(fleece)), f"Wear the {en['fleece']}"),
                (quest(31, unlock), TABLE["quest"]["unlock"][str(unlock)]["en"]),
                (quest(32), "Use Relic"),
                (quest(33, "NAMES/Ratau", 50, 20), "Bet 50 Wool against Ratau (20/50)"),
                (quest(39, 8, 3), "Build Woolhaven Decorations (3/8)")):
            with self.subTest(kind=row[0], text=text):
                self.assertEqual(self.sentence(row, WeaponPool=[], Followers=[None, None]), ("Follower Quest", text))
        self.assertEqual(self.sentence(quest(20, int(weapon)), WeaponPool=[int(weapon)])[1],
                         f"Complete a dungeon run with {real['en']}")

    def test_no_name_the_player_typed(self):
        ritual = int(next(iter(TABLE["quest"]["ritual"])))
        for name, row in (("a gift for a follower", quest(8, 62, 7, -1, [])), ("the renamed keeper", quest(8, TABLE["keeper_quest"], -1, -1, [])),
                          ("a ritual for a follower", quest(22, ritual, 7, -1, 0)), ("a follower to feed", quest(12, 1, 7)),
                          ("a follower to recruit", quest(24, 66, 1, 0, "private", 7, "")), ("a follower to find", quest(14, 7, "", 0, 0, "private", 0)),
                          ("a sentence only the code has", quest(5, 1, 1, 20, 0, 1, "Objectives/Own", False)), ("damaged", quest(4)),
                          ("unknown kind", quest(77)), ("unknown building", quest(4, 99999, 1, 0, False))):
            with self.subTest(name):
                card = self.card(Objectives=[row], MysticKeeperName="private", WeaponPool=[], Followers=[])
                self.assertEqual((card["chapter"], card["objective"]), (None, None))
                self.assertNotIn("private", json.dumps(card))
                self.assertEqual(self.sentence(row, quest(32), MysticKeeperName="private")[1], "Use Relic")

    def test_the_pinned_quest_goes_first_and_a_finished_one_never(self):
        rows = [quest(32, id="1"), quest(27, id="2"), quest(25, 1, id="3"), quest(8, 53, -1, -1, [], id="4", done=True)]
        self.assertEqual(self.sentence(*rows)[1], "Use Relic")
        self.assertEqual(self.sentence(*rows, TrackedObjectiveGroupIDs=["4", "3", "2"])[1], "Return with more Followers")
        rows[2][1][3] = True
        self.assertEqual(self.sentence(*rows, TrackedObjectiveGroupIDs=["4", "3", "2"])[1], "Shoot 5 Enemies")

    def test_without_the_world_the_metadata_is_still_a_card(self):
        self.card(PlayerFoundTrinkets=[1, 2])
        for damage in (b"", b"E" + bytes(47), b"\xc1", compressed([1, 2, 3, 4])[:-1]):
            with self.subTest(damage=damage[:4]):
                (self.folder / "slot_0.mp").write_bytes(damage)
                card = reader.read(self.folder)
                self.assertEqual((card["place"], list(card["progress"])), ("Day 12", ["day", "followers", "play_seconds", "bishops", "bishops_total"]))


STAGES = Path(__file__).parent / "stages"
# day, followers, whole seconds, completion, Woolhaven, tarot, relics, forms, fleeces, doctrines, robes, lore
GOLDEN = [
    ("json_2024", 374, 28, 273499, 93, None, "49/66", "54/72", "69/69", "11/11", "48/48", "24/24", "15/15"),
    ("stage_00_slot10", 378, 24, 276807, 95, None, "49/85", "54/72", "70/101", "11/25", "48/56", "24/36", "15/15"),
    ("stage_01_bak_274", 499, 38, 328307, 98, 80, "75/85", "72/72", "111/114", "23/25", "55/56", "31/36", "21/28"),
    ("stage_02_bak_277", 500, 37, 328480, 98, 82, "75/85", "72/72", "111/114", "24/25", "55/56", "31/36", "27/28"),
    ("stage_03_bak_280", 500, 37, 328482, 98, 82, "75/85", "72/72", "111/114", "24/25", "55/56", "31/36", "27/28"),
    ("stage_04_bak_283", 500, 37, 328504, 98, 82, "75/85", "72/72", "111/114", "24/25", "55/56", "31/36", "27/28"),
]


@unittest.skipUnless(all((STAGES / row[0]).is_dir() for row in GOLDEN), "the saves stay on the maintainer's computer")
class RealSaveTests(unittest.TestCase):
    def test_the_numbers_of_the_menus(self):
        for name, day, followers, seconds, completion, woolhaven, *values in GOLDEN:
            with self.subTest(name):
                progress = reader.read(STAGES / name)["progress"]
                self.assertEqual((progress["day"], progress["followers"], int(progress["play_seconds"]), progress["completion"],
                                  progress.get("woolhaven")), (day, followers, seconds, completion, woolhaven))
                self.assertEqual([f"{progress[key]}/{progress[key + '_total']}" for key in
                                  ("tarot", "relics", "forms", "fleeces", "doctrines", "robes", "lore")], values)
                self.assertEqual((progress["bishops"], progress["bishops_total"]), (4, 4))

    def test_the_quest_on_the_screen(self):
        for language, heading, text in (("en", "Chazaq's Quest Board", "Build Bell Fountain"),
                                        ("ru", "Доска Азака", "Возвести строение «Колокольный фонтан»")):
            with self.subTest(language):
                before = os.environ.get("CONTINUE_LANG")
                os.environ["CONTINUE_LANG"] = language
                try:
                    card = reader.read(STAGES / "stage_04_bak_283")
                finally:
                    os.environ.pop("CONTINUE_LANG") if before is None else os.environ.update(CONTINUE_LANG=before)
                self.assertEqual((card["chapter"], card["objective"]), (heading, text))


if __name__ == "__main__":
    unittest.main()
