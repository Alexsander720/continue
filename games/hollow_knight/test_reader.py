"""Hollow Knight: saves made here field by field, the numbers of real saves, and the script that reads the files of the game."""
import base64
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
from ddsaves import _aes, hollow_knight as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("hollow_knight")
ZONES = TABLE["zone_order"]
HEADER = bytes.fromhex("0001000000ffffffff01000000000000000601000000")      # one string, as BinaryFormatter writes it


def encrypt(key, data):
    """AES forwards, block by block: the reader itself can only go backwards."""
    box, keys = _aes._tables()[0], _aes._round_keys(key)
    result = bytearray()
    for start in range(0, len(data), 16):
        state = [a ^ b for a, b in zip(data[start:start + 16], keys[0])]
        for number, round_key in enumerate(keys[1:], 1):
            state = [box[state[(at + 4 * (at % 4)) % 16]] for at in range(16)]
            if number < len(keys) - 1:
                columns = [state[at:at + 4] for at in range(0, 16, 4)]
                pairs = [(byte, column[(at + 1) % 4] ^ byte, column[0] ^ column[1] ^ column[2] ^ column[3])
                         for column in columns for at, byte in enumerate(column)]
                state = [byte ^ whole ^ (pair << 1 ^ (0x11B if pair & 0x80 else 0)) for byte, pair, whole in pairs]
            state = [a ^ b for a, b in zip(state, round_key)]
        result += bytes(state)
    return bytes(result)


def pack(text):
    """Encryption.Encrypt and BinaryFormatter.Serialize of the game."""
    raw = text if isinstance(text, bytes) else text.encode("utf-8")
    raw += bytes([16 - len(raw) % 16]) * (16 - len(raw) % 16)
    body = base64.b64encode(encrypt(reader.KEY, raw))
    size, length = len(body), b""
    while size > 127:
        length, size = length + bytes([size & 127 | 128]), size >> 7
    return HEADER + length + bytes([size]) + body + b"\x0b"


def player(zone="CROSSROADS", **fields):
    known = {"version": "1.5.12620", "playTime": 6664.25, "maxHealth": 7, "maxHealthBase": 5, "MPReserveMax": 0, "geo": 44,
             "nailSmithUpgrades": 0, "completionPercentage": 19.0, "charmsOwned": 5, "grubsCollected": 9, "dreamOrbs": 0,
             "fireballLevel": 1, "quakeLevel": 1, "screamLevel": 0, "mapZone": ZONES.index(zone), "permadeathMode": 0,
             "bossRushMode": False, "hasJournal": False, "journalEntriesCompleted": 49, "journalEntriesTotal": 146,
             "soulLimited": False, "shadeScene": "None", "shadeMapZone": "", "geoPool": 0}
    return known | fields


def flags(kind, count):
    return dict.fromkeys(TABLE["flags"][kind][:count], True)


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "user1.dat"
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, zone="CROSSROADS", **fields):
        self.path.write_bytes(pack(json.dumps({"playerData": player(zone, **fields), "sceneData": {}})))
        return reader.read(self.path)

    def shown(self, card):
        """{id: value} of the single facts and of the cells of both rows."""
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["place"], card["facts"], card.get("proven"), card.get("source_path")), (None, [], None, None))


class Lines(Case):
    def test_the_zone(self):
        for zone, name in (("TOWN", "Dirtmouth"), ("MINES", "Crystal Peak"), ("GODSEEKER_WASTE", "Junk Pit"), ("NONE", None),
                           ("TEST_AREA", None)):
            with self.subTest(zone=zone):
                card = self.card(zone)
                self.assertEqual((card["place"], card["chapter"], card["objective"]), (name, None, None))
                self.assertEqual("place" in card["proven"], name is not None)
        self.assertIsNone(self.card(mapZone=len(ZONES))["place"])     # a zone of a later version

    def test_steel_soul(self):
        self.assertEqual(self.card(permadeathMode=1)["chapter"], "Steel Soul")
        lost = self.card(permadeathMode=2, soulLimited=True, shadeScene="Crossroads_01", shadeMapZone="CROSSROADS")
        self.assertEqual((lost["chapter"], lost["objective"]), ("Steel Soul: the journey is over", None))

    def test_the_shade_waits(self):
        fallen = {"soulLimited": True, "shadeScene": "Mines_05", "shadeMapZone": "MINES", "geoPool": 1245, "geo": 0}
        card = self.card("TOWN", **fallen)
        self.assertEqual((card["place"], card["objective"]), ("Dirtmouth", "Your Shade waits: Crystal Peak, 1,245 Geo"))
        self.assertEqual(card["progress"]["objective_desc"], card["objective"])
        self.assertIn("objective", card["proven"])
        self.assertEqual(self.card(**fallen | {"geoPool": 0})["objective"], "Your Shade waits: Crystal Peak")
        for changed in ({"soulLimited": False}, {"shadeScene": "None"}, {"shadeScene": ""}, {"shadeMapZone": "SOMEWHERE"},
                        {"shadeMapZone": None}):
            with self.subTest(changed=changed):
                self.assertIsNone(self.card(**fallen | changed)["objective"])

    def test_every_language(self):
        expected = {"en": ("Crystal Peak", "Steel Soul", "Hunter's Journal"), "ru": ("Кристальный пик", "Стальная душа", "Журнал охотника"),
                    "uk": ("Crystal Peak", "Сталева душа", "Журнал мисливця"), "de": ("Crystal Peak", "Seele aus Stahl", "Journal des Jägers"),
                    "es": ("Crystal Peak", "Alma de Acero", "Diario del Cazador"), "pt-br": ("Crystal Peak", "Alma de Aço", "Diário do Caçador"),
                    "zh-cn": ("Crystal Peak", "钢铁之魂", "猎人日志")}
        for code, (zone, mode, journal) in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card("MINES", permadeathMode=1, hasJournal=True, soulLimited=True, shadeScene="x", shadeMapZone="MINES",
                                 geoPool=1245)
                names = {cell["key"]: cell["name"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
                self.assertEqual((card["place"], card["chapter"], names["journal"]), (zone, mode, journal))
                self.assertIn(zone, card["objective"])
                self.assertNotIn("{", card["objective"])


class Facts(Case):
    def test_what_the_save_slot_of_the_game_shows(self):
        """Masks without the ones a charm lends, whole soul vessels, the nail by its name."""
        shown = self.shown(self.card(maxHealth=8, maxHealthBase=6, MPReserveMax=66, nailSmithUpgrades=2, geo=5417, completionPercentage=70.0))
        self.assertEqual([shown[key] for key in ("completion", "masks", "soul_vessels", "nail", "geo", "play_time")],
                         ["70%", "6/9", "2/3", "Channelled Nail", "5,417", "1 h 51 min"])

    def test_a_new_game(self):
        shown = self.shown(self.card(playTime=30.5, completionPercentage=0.0, geo=0, charmsOwned=0, grubsCollected=0, fireballLevel=0, quakeLevel=0))
        self.assertEqual(shown, {"masks": "5/9", "nail": "Old Nail", "geo": "0"})

    def test_counters(self):
        card = self.card(charmsOwned=28, grubsCollected=30, fireballLevel=2, quakeLevel=1, screamLevel=1, hasDreamNail=True, dreamOrbs=787,
                         hasJournal=True, bossDoorStateTier1={"completed": True}, bossDoorStateTier2={"completed": False},
                         **flags("dreamers", 2), **flags("bosses", 11), **flags("warrior_dreams", 5), **flags("trials", 1),
                         **flags("abilities", 6), **flags("nail_arts", 3))
        shown = self.shown(card)
        self.assertEqual({key: shown[key] for key in reader.FOUND + reader.POWERS},
                         {"dreamers": "2/3", "bosses": "11/15", "warrior_dreams": "5/7", "charms": "28/40", "grubs": "30/46",
                          "journal": "49/146", "trials": "1/3", "pantheons": "1/5", "abilities": "6/7", "spells": "4/6",
                          "nail_arts": "3/3", "essence": "787/2,400"})
        rows = {fact["id"]: [cell["key"] for cell in fact["groups"][0]["people"]] for fact in card["facts"] if "groups" in fact}
        self.assertEqual(rows, {"hallownest": list(reader.FOUND), "powers": list(reader.POWERS)})

    def test_nothing_found_is_not_shown(self):
        shown = self.shown(self.card(charmsOwned=0, dreamOrbs=30, journalEntriesCompleted=49))
        self.assertFalse({"dreamers", "bosses", "charms", "journal", "essence", "pantheons", "nail_arts"} & set(shown))
        self.assertEqual(shown["grubs"], "9/46")

    def test_a_flag_counts_only_when_it_is_true(self):
        self.assertNotIn("bosses", self.shown(self.card(killedFalseKnight=1, hornet1Defeated="True", killedMawlek=None)))

    def test_essence_beyond_the_last_reward(self):
        self.assertEqual(self.shown(self.card(hasDreamNail=True, dreamOrbs=12395))["essence"], "2,400/2,400")

    def test_godseeker(self):
        """The mode gives every charm and skill away at the start, and the game itself hides Geo and the percentage."""
        everything = {flag: True for kind, names in TABLE["flags"].items() if kind != "pantheons" for flag in names}
        card = self.card("GODS_GLORY", bossRushMode=True, charmsOwned=40, maxHealthBase=9, MPReserveMax=99,
                         bossDoorStateTier1={"completed": True}, bossDoorStateTier5={"completed": True}, **everything)
        self.assertEqual((card["place"], card["chapter"]), ("Godhome", None))
        self.assertEqual(self.shown(card), {"play_time": "1 h 51 min", "pantheons": "2/5"})

    def test_an_old_version_without_the_later_fields(self):
        known = {"playTime": 130.0, "maxHealthBase": 5, "geo": 3, "mapZone": ZONES.index("CLIFFS")}
        self.path.write_bytes(pack(json.dumps({"playerData": known})))
        card = reader.read(self.path)
        self.assertEqual((card["place"], self.shown(card)), ("Howling Cliffs", {"masks": "5/9", "nail": "Old Nail", "geo": "3", "play_time": "2 min"}))


class Files(Case):
    def test_damage(self):
        good = pack(json.dumps({"playerData": player()}))
        broken = [b"", good[:10], good[:-200], b"x" * 500, HEADER + b"\x04!!!!", pack("[]"), pack("{}"), pack('{"playerData": 5}'),
                  pack('{"playerData": '), pack("[" * 50_000), pack(b"\xff\xfe\x00")]
        randomness = random.Random(7)
        for _ in range(40):
            raw = bytearray(good)
            raw[randomness.randrange(26, len(raw) - 2)] ^= 1 << randomness.randrange(7)
            broken.append(bytes(raw))
        for raw in broken:
            self.path.write_bytes(raw)
            card = reader.read(self.path)
            if card["facts"]:       # a bit inside a number or a name of the JSON may still leave a readable save
                self.assertLessEqual(len(json.dumps(card)), 20_000)
            else:
                self.refused(card)

    def test_values_of_a_wrong_kind(self):
        for fields in ({"mapZone": "TOWN"}, {"mapZone": -1}, {"geo": 1.5}, {"geo": -1}, {"geo": 10 ** 12}, {"playTime": "long"},
                       {"playTime": float("nan")}, {"completionPercentage": float("inf")}, {"maxHealthBase": 90}, {"charmsOwned": 41},
                       {"nailSmithUpgrades": 5}, {"permadeathMode": 3}, {"fireballLevel": 3}, {"grubsCollected": True},
                       {"soulLimited": True, "shadeScene": "x", "shadeMapZone": "MINES", "geoPool": "many"}):
            with self.subTest(fields=fields):
                self.refused(self.card(**fields))

    def test_the_newest_slot_and_no_copies(self):
        for name, grubs, time in (("user1.dat", 1, 10), ("user3.dat", 3, 30), ("user2.dat", 2, 20), ("user3.dat.bak1", 40, 50),
                                  ("user1_1.5.78.11833.dat", 41, 60), ("shared.dat", 42, 70), ("user5.dat", 43, 80)):
            (self.root / name).write_bytes(pack(json.dumps({"playerData": player(grubsCollected=grubs)})))
            os.utime(self.root / name, (time, time))
        self.assertEqual(reader.read(self.root)["progress"]["grubs"], 3)

    def test_where_the_game_keeps_them(self):
        for number, name in enumerate(("windows/" + reader.WINDOWS_DIR, "proton/" + reader.WINDOWS_DIR, "home/" + reader.NATIVE_DIRS[0]), 1):
            folder = self.root / name
            folder.mkdir(parents=True)
            (folder / "user1.dat").write_bytes(pack(json.dumps({"playerData": player(grubsCollected=number)})))
            os.utime(folder / "user1.dat", (number, number))
            with patch.dict(os.environ, USERPROFILE=str(self.root / "windows")), \
                    patch.object(reader, "proton_user", return_value=[self.root / "proton"]), \
                    patch.object(reader, "deck_home", return_value=self.root / "home"):
                self.assertEqual(reader.read()["progress"]["grubs"], number)

    def test_the_sandbox_lets_the_reader_see_the_native_folder(self):
        import reader_sandbox
        native = self.root / reader.NATIVE_DIRS[0]
        native.mkdir(parents=True)
        with patch.object(reader_sandbox._common, "deck_home", return_value=self.root):
            self.assertIn(native, reader_sandbox.reader_native_dirs("hollow_knight"))

    def test_missing_paths(self):
        self.refused(reader.read(self.root / "missing"))
        self.refused(reader.read(self.root))


class Tables(unittest.TestCase):
    """The script of the maintainer, on small files made here."""

    def setUp(self):
        import tables
        self.tables = tables

    def test_a_tree_of_steam(self):
        def text(key, value):
            return b"\1" + key + b"\0" + value.encode() + b"\0"
        raw = (b"\0" b"367520\0" b"\0" b"stats\0" b"\0" b"1\0" b"\0" b"bits\0" b"\0" b"0\0" + text(b"name", "CHARMED") + b"\2bit\0\5\0\0\0"
               b"\0display\0" b"\0name\0" + text(b"english", "Charmed ") + b"\x08\0desc\0" + text(b"english", "Acquire your first Charm")
               + b"\x08" * 8)
        self.assertEqual(self.tables.achievements(raw)["CHARMED"]["en"], ("Charmed", "Acquire your first Charm"))
        with self.assertRaises(ValueError):
            self.tables.binary_vdf(b"\x09x\0")

    def test_the_game_must_still_count_to_112(self):
        code = ("void CountGameCompletion() { if (killedFalseKnight)\n{\ncompletionPercentage += 1f;\n} if (colosseumBronzeCompleted)\n"
                "{\ncompletionPercentage += 1f;\n} completionPercentage += maxHealthBase - 5; } void CountCharms() { charmsOwned++; } "
                "public void AddGGPlayerDataOverrides() { nailSmithUpgrades = 4; } maxHealthCap = 9; MPReserveCap = 99;")
        with self.assertRaisesRegex(ValueError, "112"):
            self.tables.completion(code)

    def test_the_shipped_table(self):
        self.assertEqual(TABLE["total"], {"spells": 6, "nail": 4, "charms": 40, "masks": 9, "soul_vessels": 3, "grubs": 46, "essence": 2400})
        self.assertEqual({kind: len(names) for kind, names in TABLE["flags"].items()},
                         {"dreamers": 3, "bosses": 15, "warrior_dreams": 7, "trials": 3, "abilities": 7, "nail_arts": 3, "pantheons": 5})
        self.assertEqual((len(ZONES), ZONES[4], len(TABLE["zones"]), len(TABLE["nails"])), (52, "TOWN", 50, 5))
        for names in (*TABLE["zones"].values(), *TABLE["nails"]):
            self.assertEqual(set(names), {"en", "ru"})
        for word, names in TABLE["word"].items():
            self.assertEqual(set(names), set(LANGUAGES), word)
            self.assertEqual({tuple(part in name for part in ("{zone}", "{geo}")) for name in names.values()},
                             {(word.startswith("shade"), word == "shade")}, word)


@unittest.skipUnless((HERE / "stages/stage_01_ebe01fb/user1.dat").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ORDER = ("completion", "masks", "soul_vessels", "dreamers", "bosses", "warrior_dreams", "charms", "grubs", "trials", "pantheons",
             "abilities", "spells", "nail_arts", "essence")
    ANSWERS = {     # counted by hand from the JSON
        "stage_01_ebe01fb": ("Dirtmouth", "Steel Soul", 19, 5, 0, 0, 4, 0, 5, 9, 0, 0, 3, 2, 0, 0),
        "stage_02_7ff1658": ("City of Tears", "Steel Soul", 23, 5, 0, 0, 5, 0, 6, 9, 0, 0, 4, 2, 0, 1),
        "stage_03_92ee161": ("Teacher’s Archives", "Steel Soul", 27, 5, 0, 2, 7, 0, 6, 9, 0, 0, 4, 2, 0, 21),
        "stage_04_0390442": ("Beast’s Den", "Steel Soul", 28, 5, 0, 3, 7, 0, 6, 11, 0, 0, 4, 2, 0, 21),
        "stage_05_c8f05fa": ("Greenpath", "Steel Soul", 53, 6, 0, 3, 8, 3, 24, 19, 0, 0, 4, 2, 2, 407),
        "stage_06_183a05e": ("City of Tears", "Steel Soul", 70, 6, 0, 3, 11, 5, 28, 30, 1, 0, 6, 3, 3, 787),
        "stage_07_fa9556c": ("Black Egg", "Steel Soul", 74, 6, 0, 3, 11, 5, 29, 30, 1, 0, 7, 4, 3, 787),
        "stage_08_92112ac": ("Ancient Basin", "Steel Soul", 96, 8, 2, 3, 15, 7, 38, 46, 1, 0, 7, 5, 3, 2023),
        "crosscheck_teddy171_c13aa27": ("White Palace", None, 110, 9, 3, 3, 15, 7, 40, 46, 3, 2, 7, 6, 3, 2400)}

    def cards(self):
        with patch.dict(os.environ, CONTINUE_LANG="en"):
            for name in self.ANSWERS:
                yield name, reader.read(HERE / "stages" / name)

    def test_known_answers(self):
        for name, card in self.cards():
            with self.subTest(stage=name):
                progress = card["progress"]
                self.assertEqual((card["place"], card["chapter"], *(progress[key] for key in self.ORDER)), self.ANSWERS[name])

    def test_the_percentage_is_the_sum_of_what_the_card_counts(self):
        """112 % of the game, without the Dream Nail (3), the Grimm Troupe (2) and the finding of Godhome (1)."""
        for name, card in self.cards():
            progress, raw = card["progress"], reader.decrypt((HERE / "stages" / name / "user1.dat").read_bytes())["playerData"]
            rest = sum(raw[flag] is True for flag in ("hasDreamNail", "dreamNailUpgraded", "mothDeparted", "killedGrimm", "hasGodfinder"))
            rest += raw["killedNightmareGrimm"] or raw["destroyedNightmareLantern"]
            counted = (sum(progress[key] for key in ("charms", "bosses", "trials", "warrior_dreams", "spells", "nail_arts", "dreamers"))
                       + 2 * progress["abilities"] + progress["masks"] - 5 + progress["soul_vessels"] + raw["nailSmithUpgrades"]
                       + sum(raw[f"bossDoorStateTier{number}"]["completed"] for number in range(1, 5)))
            with self.subTest(stage=name):
                self.assertEqual(counted + rest, progress["completion"])

    def test_the_journal_of_the_other_player(self):
        progress = dict(self.cards())["crosscheck_teddy171_c13aa27"]["progress"]
        self.assertEqual((progress["journal"], progress["journal_total"]), (148, 154))


if __name__ == "__main__":
    unittest.main()
