"""Nine Sols: saves made here field by field, the numbers of real saves, and the script that reads the files of the game."""
import json
import os
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "plugin/py_modules"), str(HERE)]
from ddsaves import nine_sols as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402

TABLE = table("nine_sols")
NAMES, ZONES, MAPS, LISTS = (TABLE[key] for key in ("names", "zones", "maps", "lists"))
ENDINGS = ("finishedCreditRoll", "secondTimePlay", "trueEndTriggered", "badEndTriggered")


def zone(title, own=True):
    """The id of a scene by its English title: the one that has the map, or a room behind its doors."""
    return next(ident for ident, row in ZONES.items()
                if NAMES[row["name"]]["en"] == title and row.get("map") and (row["map"] == ident) is own)


WAREHOUSE = zone("Boundless Repository")          # its map counts 5 resources, 2 pieces of information, 1 miniboss
HOME = zone("Four Seasons Pavilion")
# What openssl makes of a small meta.txt and flags.txt: aes-128-cbc with the key and the first block of the game, then base64.
META = ("Vt+64/Pk+ZKn1zG9RBdhLT2Uq67AbI9Nl7tI88s+TOUaJyNHRMOMG9LE16GqnpswDgcIufn9BygvjFbWLBVPdYHcbjzBV6Nnyv2FZH5PgbG6I4b8GVWZ9bHX"
        "GjyIMQATGKphLiv85N2QIGbhqrBcm5B51OUZoVVKY+nzTwdgtncZpMfHIP80hh2INr6208u+iqlx/+ua755eB2OEvRKN/A==")
FLAGS = "tgT+NU+vOBj9zEHma/mnPMuwGlUkXXtamk3olurfk1lsffe9gPxkHqThUrCbuix3xyVTOaijfKKn/Ml9NdtT2Doh23Qy8EqXcNGeD+1SZo8="


def msgpack(value):
    """The few kinds of MessagePack a save is made of."""
    if value is None or isinstance(value, bool):
        return b"\xc0" if value is None else b"\xc3" if value else b"\xc2"
    if isinstance(value, int):
        return b"\xd2" + struct.pack(">i", value)
    if isinstance(value, float):
        return b"\xcb" + struct.pack(">d", value)
    if isinstance(value, str):
        return b"\xdb" + struct.pack(">I", len(value.encode())) + value.encode()
    if isinstance(value, list):
        return b"\xdd" + struct.pack(">I", len(value)) + b"".join(map(msgpack, value))
    return b"\xdf" + struct.pack(">I", len(value)) + b"".join(msgpack(key) + msgpack(item) for key, item in value.items())


def deflate(data):
    packer = zlib.compressobj(6, zlib.DEFLATED, -15)
    return packer.compress(data) + packer.flush()


def save(meta, flags):
    return deflate(msgpack([1, json.dumps(meta), flags]))


def slot(scene=HOME, **fields):
    known = {"exist": True, "lastTeleportPointPath": "", "atSceneGuid": scene, "gold": 1699, "level": 7, "exp": 1240, "skillPointLeft": 2,
             "playTime": 8789.36328125, "deathCount": 3.0, **dict.fromkeys(ENDINGS, False), "gameMode": 0}
    return known | fields


def taken(idents, field="acquired"):
    return {ident: {"unlocked": True, "acquired": False, "equipped": False} | {field: True} for ident in idents}


def on_the_map(kind, count, zones=MAPS):
    return {ident: {"field": True} for ident in [ident for key in zones for ident in MAPS[key].get(kind, ())][:count]}


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "flags.sav"
        self.language("en")

    def language(self, code):
        change = patch.dict(os.environ, CONTINUE_LANG=code)
        change.start()
        self.addCleanup(change.stop)

    def card(self, flags=None, scene=HOME, **fields):
        self.path.write_bytes(save(slot(scene, **fields), flags or {}))
        return reader.read(self.path)

    def shown(self, card):
        """{id: value} of the single facts and of the cells of both rows."""
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["place"], card["facts"], card.get("proven"), card.get("source_path")), (None, [], None, None))


class Lines(Case):
    def test_the_zone(self):
        for scene, title in ((HOME, "Four Seasons Pavilion"), (zone("Council Hall", own=False), "Council Hall"),
                             (next(key for key, row in ZONES.items() if row["scene"] == "A0_S1_intro_morning"), "Peach Blossom Village")):
            with self.subTest(title=title):
                card = self.card(scene=scene)
                self.assertEqual((card["place"], card["chapter"], card["objective"]), (title, None, None))
                self.assertIn("place", card["proven"])

    def test_a_scene_without_map_data_takes_the_title_of_the_root_node(self):
        node, name = next(iter(TABLE["nodes"].items()))
        self.assertEqual(self.card(scene="", lastTeleportPointPath=node)["place"], NAMES[name]["en"])
        for scene, last in (("", ""), ("a scene of a later version", "a node of a later version"), (None, None), (5, [])):
            with self.subTest(scene=scene, node=last):
                card = self.card(scene=scene, lastTeleportPointPath=last)
                self.assertIsNone(card["place"])
                self.assertNotIn("place", card["proven"])

    def test_after_an_ending(self):
        for flag in ENDINGS:
            with self.subTest(flag=flag):
                self.assertEqual(self.card(**{flag: True})["chapter"], "Story completed")
        self.assertIsNone(self.card(finishedCreditRoll=1)["chapter"])

    def test_battle_memories(self):
        """The mode of boss fights begins with everything unlocked: only the place and the time belong to the player."""
        flags = taken(LISTS["jades"]) | {TABLE["dropped"]: {"HasDeadRecord": True, "DeadScene": ZONES[HOME]["scene"], "ContainMoney": 5}}
        card = self.card(flags, memoryMode=True, finishedCreditRoll=True)
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Four Seasons Pavilion", "Battle Memories", None))
        self.assertEqual((self.shown(card), card["nonmonotonic"]), ({"play_time": "2 h 26 min"}, {}))

    def test_the_drops_of_the_last_death(self):
        def lost(scene, jin=816, has=True):
            chip = taken([MAPS[HOME]["chip"]])      # what is left in the zone gives way to the drops
            return self.card(chip | {TABLE["dropped"]: {"HasDeadRecord": has, "DeadScene": scene, "ContainEXP": 20, "ContainMoney": jin}})
        card = lost(ZONES[WAREHOUSE]["scene"], 1816)
        self.assertEqual((card["place"], card["objective"]), ("Four Seasons Pavilion", "Lost at the last death: Boundless Repository (Jin: 1,816)"))
        self.assertEqual(card["progress"]["objective_desc"], card["objective"])
        self.assertIn("objective", card["proven"])
        self.assertEqual(lost(ZONES[WAREHOUSE]["scene"], 0)["objective"], "Lost at the last death: Boundless Repository")
        for scene, has in ((ZONES[WAREHOUSE]["scene"], False), ("", True), (None, True), ("a scene of a later version", True)):
            with self.subTest(scene=scene, has=has):
                self.assertTrue(lost(scene, has=has)["objective"].startswith("Left in this area: "))

    def test_what_is_left_in_the_zone(self):
        """The game shows the numbers of a map once the player has its chip."""
        def left(**found):
            flags = {ident: row for kind, count in found.items() for ident, row in on_the_map(kind, count, [WAREHOUSE]).items()}
            return flags | taken([MAPS[WAREHOUSE]["chip"]])
        room = zone("Boundless Repository", own=False)
        for scene in (WAREHOUSE, room):
            for found, line in (({}, "resources 5, information 2, minibosses 1"), ({"resources": 3, "mini_bosses": 1}, "resources 2, information 2"),
                                ({"resources": 5, "information": 1, "mini_bosses": 1}, "information 1")):
                with self.subTest(scene=scene[:8], found=found):
                    self.assertEqual(self.card(left(**found), scene=scene)["objective"], "Left in this area: " + line)
        self.assertIsNone(self.card(left(resources=5, information=2, mini_bosses=1), scene=WAREHOUSE)["objective"])
        self.assertIsNone(self.card(scene=WAREHOUSE)["objective"])          # no chip yet

    def test_every_language(self):
        chip = taken([MAPS[WAREHOUSE]["chip"]])
        expected = {"en": ("Boundless Repository", "Skills", "Left in this area: resources 5, information 2, minibosses 1"),
                    "ru": ("Необъятное хранилище", "Умения", "Осталось в этой зоне: ресурсы 5, информация 2, мини-боссы 1"),
                    "uk": ("Незмірне сховище", "Уміння", "Лишилося в цій зоні: ресурси 5, інформація 2, мінібоси 1"),
                    "de": ("Grenzenloses Lager", "Fähigkeiten", "Noch offen in diesem Gebiet: Ressourcen 5, Informationen 2, Minibosse 1"),
                    "es": ("Repositorio Infinito", "Habilidades", "Queda en esta zona: recursos 5, información 2, minijefes 1"),
                    "pt-br": ("Repositório Sem Limites", "Habilidades", "Falta nesta área: recursos 5, informações 2, mini-chefes 1"),
                    "zh-cn": ("天仓地库", "经络", "此区域还剩：物资 5、资讯 2、小头目 1")}
        self.assertEqual(set(expected), set(LANGUAGES))
        for code, (place, skills, line) in expected.items():
            with self.subTest(language=code):
                self.language(code)
                card = self.card(chip | taken(LISTS["skills"][:3]), scene=WAREHOUSE)
                names = {cell["key"]: cell["name"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
                self.assertEqual((card["place"], names["skills"], card["objective"]), (place, skills, line))


class Facts(Case):
    def test_the_numbers_of_the_slot(self):
        shown = self.shown(self.card(gold=12340, level=30, skillPointLeft=1, deathCount=191.0))
        self.assertEqual(shown, {"yi_level": "30", "free_points": "1", "jin": "12,340", "deaths": "191", "play_time": "2 h 26 min"})
        labels = {fact["id"]: fact["label"] for fact in self.card()["facts"]}
        self.assertEqual((labels["yi_level"], labels["free_points"], labels["jin"]), ("Level", "Skill Points", "Jin"))

    def test_a_new_game(self):
        card = self.card(gold=0, level=0, skillPointLeft=0, deathCount=0, playTime=30.5)
        self.assertEqual(card["facts"], [])
        self.assertEqual({card["progress"][key] for key in (*reader.WORLD, *reader.HERO, "deaths", "jin")}, {0})
        self.assertEqual(card["place"], "Four Seasons Pavilion")

    def test_counters(self):
        flags = {ident: row for kind, count in (("mini_bosses", 10), ("resources", 70), ("information", 28))
                 for ident, row in on_the_map(kind, count).items()}
        flags |= taken(LISTS["seals"][:5]) | taken(LISTS["skills"]) | taken(LISTS["jades"][:13]) | taken(LISTS["poisons"][:11])
        flags |= taken(LISTS["characters"][:20], "unlocked") | taken(LISTS["objects"][:23], "unlocked")
        flags |= taken(LISTS["arrows"][:5], "unlocked")         # a better arrow took the place of the first ones
        card = self.card(flags)
        shown = self.shown(card)
        self.assertEqual({key: shown[key] for key in (*reader.WORLD, *reader.HERO)},
                         {"seals": "5/8", "mini_bosses": "10/13", "resources": "70/150", "information": "28/46", "database": "43/74",
                          "skills": "36/36", "jades": "13/28", "arrows": "5/9", "poisons": "11/15"})
        rows = {fact["id"]: (fact["groups"][0]["label"], [cell["key"] for cell in fact["groups"][0]["people"]])
                for fact in card["facts"] if "groups" in fact}
        self.assertEqual(rows, {"new_kunlun": ("New Kunlun", list(reader.WORLD)), "status": ("Status", list(reader.HERO))})

    def test_a_flag_counts_only_when_it_is_true(self):
        first, second, third, fourth = LISTS["jades"][:4]
        flags = {first: {"acquired": 1}, second: {"acquired": "true"}, third: {"unlocked": True}, fourth: [True]}
        self.assertNotIn("jades", self.shown(self.card(flags)))

    def test_things_outside_the_collections_do_not_count(self):
        """The file has more jades, skills and database pages than the released game."""
        flags = taken([f"{number:032x}JadeData" for number in range(40)]) | taken([f"{number:032x}EncyclopediaItem" for number in range(9)], "unlocked")
        self.assertEqual({fact["id"] for fact in self.card(flags)["facts"] if "groups" in fact}, set())


class Files(Case):
    def test_damage(self):
        good = save(slot(), taken(LISTS["jades"][:3]))
        flags = {LISTS["jades"][0]: {"acquired": True}}
        broken = [b"", good[:-9], good[: len(good) // 2], b"x" * 500, deflate(b""), deflate(msgpack([])), deflate(msgpack({})),
                  deflate(msgpack([1, json.dumps(slot())])), deflate(msgpack([1, slot(), flags])), deflate(msgpack([1, "{", flags])),
                  deflate(msgpack([1, "[]", flags])), deflate(msgpack([1, json.dumps(slot()), [flags]])), deflate(b"\xdf\xff\xff\xff\xff"),
                  deflate(b"\x91" * 5000), deflate(msgpack([1, "[" * 50_000, flags]))]
        randomness = random.Random(9)
        for _ in range(60):
            raw = bytearray(good)
            raw[randomness.randrange(len(raw))] ^= 1 << randomness.randrange(8)
            broken.append(bytes(raw))
        for raw in broken:
            self.path.write_bytes(raw)
            card = reader.read(self.path)
            if card.get("source_path"):     # a bit inside a number or an id may still leave a readable save
                self.assertLessEqual(len(json.dumps(card)), 20_000)
            else:
                self.refused(card)

    def test_a_file_that_unpacks_without_end(self):
        self.path.write_bytes(deflate(b"\xc0" * 100_000))
        with patch.object(reader, "MAX_DECOMPRESSED_BYTES", 50_000):
            self.refused(reader.read(self.path))

    def test_values_of_a_wrong_kind(self):
        for fields in ({"level": "7"}, {"level": True}, {"gold": -1}, {"gold": 10 ** 12}, {"playTime": "long"}, {"playTime": float("nan")},
                       {"playTime": float("inf")}, {"deathCount": None}, {"skillPointLeft": [2]}):
            with self.subTest(fields=fields):
                self.refused(self.card(**fields))
        flags = {TABLE["dropped"]: {"HasDeadRecord": True, "DeadScene": ZONES[HOME]["scene"], "ContainMoney": "many"}}
        self.refused(self.card(flags))

    def test_the_newest_slot_and_no_copies(self):
        """saveslot0_BeforeNoReturnPoint is the copy the game makes before the last fight."""
        for folder, level, time in (("saveslot0", 1, 10), ("saveslot2", 3, 30), ("saveslot1", 2, 20), ("saveslot0_BeforeNoReturnPoint", 40, 50),
                                    ("Backup", 41, 60), ("saveslot", 42, 70)):
            (self.root / folder).mkdir()
            path = self.root / folder / "flags.sav"
            path.write_bytes(save(slot(level=level), {}))
            os.utime(path, (time, time))
        self.assertEqual(reader.read(self.root)["progress"]["yi_level"], 3)

    def test_the_format_of_the_first_versions(self):
        (self.root / "meta.txt").write_text(META, encoding="ascii")
        (self.root / "flags.txt").write_text(FLAGS, encoding="ascii")
        card = reader.read(self.root)
        self.assertEqual((card["place"], card["source_path"]), ("Four Seasons Pavilion", str(self.root / "flags.txt")))
        self.assertEqual(self.shown(card), {"yi_level": "7", "free_points": "2", "jin": "1,699", "deaths": "3", "play_time": "2 h 26 min", "seals": "1/8"})
        self.card(level=8)                  # the game has written the new file since then
        self.assertEqual(reader.read(self.root)["progress"]["yi_level"], 8)

    def test_damage_of_the_old_format(self):
        for meta, flags in ((META[:-4], FLAGS), (META, FLAGS[4:]), ("", FLAGS), (META, "?"), (META.replace("V", "W", 1), FLAGS), (None, FLAGS)):
            with self.subTest(meta=meta and meta[:8], flags=flags[:8]):
                (self.root / "meta.txt").unlink(missing_ok=True)
                if meta is not None:
                    (self.root / "meta.txt").write_text(meta, encoding="ascii")
                (self.root / "flags.txt").write_text(flags, encoding="ascii")
                self.refused(reader.read(self.root))

    def test_where_the_game_keeps_them(self):
        for level, name in enumerate(("windows", "proton"), 1):
            folder = self.root / name / reader.SUB / "saveslot0"
            folder.mkdir(parents=True)
            (folder / "flags.sav").write_bytes(save(slot(level=level), {}))
            os.utime(folder / "flags.sav", (level, level))
            with patch.dict(os.environ, USERPROFILE=str(self.root / "windows")), \
                    patch.object(reader, "proton_user", return_value=[self.root / "proton"]):
                self.assertEqual(reader.read()["progress"]["yi_level"], level)

    def test_missing_paths(self):
        self.refused(reader.read(self.root / "missing"))
        self.refused(reader.read(self.root))


class Tables(unittest.TestCase):
    """The script of the maintainer, on bytes made here."""

    def setUp(self):
        import tables
        self.tables = tables

    def raw(self, *parts, kind="JadeData"):
        data = b""
        for part in parts:
            if isinstance(part, str):
                body = part.encode()
                data += struct.pack("<i", len(body)) + body + b"\0" * (-len(body) % 4)
            else:
                data += struct.pack("<iq", *part) if isinstance(part, tuple) else struct.pack("<i", part)
        raw = self.tables.Raw(data, "level0", ["globalgamemanagers.assets"])
        raw.kind = kind
        return raw

    HEAD = ((0, 5), 1, (1, 77))             # owner, enabled, script

    def test_an_object_is_read_field_by_field(self):
        raw = self.raw(*self.HEAD, "Нефрит", "0123", 0, 1, 2, (0, 7), (1, 8), (0, 0))
        self.assertEqual(raw.flag(), ("Нефрит", "0123JadeData"))
        self.assertTrue(raw.bool())
        self.assertEqual(raw.list(raw.link), [("level0", 7), ("globalgamemanagers.assets", 8)])
        self.assertIsNone(raw.link())
        self.assertEqual(raw.at, len(raw.data))

    def test_a_shifted_reading_is_noticed(self):
        for parts, call in (((7,), "bool"), ((9000, 1), "text"), ((-1,), "text")):
            with self.subTest(call=call, parts=parts), self.assertRaises(ValueError):
                getattr(self.raw(*parts), call)()
        with self.assertRaises(ValueError):
            raw = self.raw(9000)
            raw.list(raw.int)

    def test_a_title(self):
        self.assertEqual(self.raw("AG_S2/Title", 0, 0, 0, 0, "", "").term(), "AG_S2/Title")
        self.assertEqual(self.raw("", 0, 0, 0, 0, "AG_S2/Spare", "").term(), "AG_S2/Spare")

    def test_a_collection(self):
        raw = self.raw(*self.HEAD, "0_JadeDataCollection", "id", 0, 1, 0, 0, 0, 2, (0, 1), (0, 2))
        self.assertEqual(self.tables.collection(raw), ("0_JadeDataCollection", [("level0", 1), ("level0", 2)]))

    def test_the_shipped_table(self):
        self.assertEqual((len(NAMES), len(ZONES), len(TABLE["nodes"]), len(MAPS)), (59, 113, 56, 43))
        totals = {key: len(rows) for key, rows in LISTS.items()}
        totals |= {kind: sum(len(row.get(kind, ())) for row in MAPS.values()) for kind in reader.COUNTED}
        self.assertEqual(totals, self.tables.EXPECTED)
        for names in (*NAMES, *TABLE["word"].values()):
            self.assertEqual(set(names), set(LANGUAGES))
            self.assertTrue(all(names.values()), names)
        for word in ("dropped", "left_here"):
            part = {"dropped": "{place}", "left_here": "{what}"}[word]
            self.assertTrue(all(text.count("{") == 1 and part in text for text in TABLE["word"][word].values()))
        self.assertTrue(all(row.get("map", key) in MAPS or "map" not in row for key, row in ZONES.items()))
        used = {row["name"] for row in ZONES.values()} | set(TABLE["nodes"].values())
        self.assertEqual(used, set(range(len(NAMES))))


@unittest.skipUnless((HERE / "stages/stage_01_goumang/flags.txt").exists(), "the real saves are not on this machine")
class RealSaves(unittest.TestCase):
    ORDER = ("yi_level", "free_points", "jin", "deaths", *reader.WORLD, *reader.HERO)
    ANSWERS = {     # counted from the two JSON documents by hand
        "stage_01_goumang": ("Agrarian Hall", None, 7, 2, 1699, 3, 1, 2, 19, 11, 18, 11, 4, 1, 0),
        "stage_02_yanlao": ("Boundless Repository", None, 10, 0, 918, 7, 2, 3, 32, 14, 24, 14, 5, 1, 1),
        "stage_03_afterladyethereal": ("Grotto of Scriptures (East)", None, 26, 1, 513, 147, 5, 10, 70, 28, 43, 29, 13, 5, 11),
        "stage_04_afterji": ("Ancient Stone Pillar", None, 28, 0, 3, 224, 6, 11, 77, 30, 45, 30, 13, 5, 11),
        "stage_05_afterfuxi": ("Empyrean Dist. (Sanctum)", None, 30, 0, 40, 191, 8, 11, 93, 35, 54, 32, 16, 7, 12),
        "stage_06_before_the_end": ("Four Seasons Pavilion", "Story completed", 30, 1, 42, 201, 8, 13, 144, 44, 65, 34, 28, 9, 15)}
    # The id of an achievement in the save and the counters that must be full for it.
    ACHIEVEMENTS = {"8d7eb9b42c52d6e43b8dd826dbf7e472": ("mini_bosses",), "3f97a4d7ef670e742ae9979589e02051": ("resources", "information"),
                    "1770132101738cb458dbd26b57188d5e": ("skills",), "b2c7ebb0dd1f24d45ae3a03e1f38b071": ("jades",),
                    "0317ad5156bb53646a8cf8937c3f2642": ("arrows",), "44f53e41e4fd7f54b9963858ccd8ead1": ("poisons",)}

    def cards(self):
        with patch.dict(os.environ, CONTINUE_LANG="en"):
            for name in self.ANSWERS:
                yield name, reader.read(HERE / "stages" / name)

    def test_known_answers(self):
        for name, card in self.cards():
            with self.subTest(stage=name):
                self.assertEqual((card["place"], card["chapter"], *(card["progress"][key] for key in self.ORDER)), self.ANSWERS[name])
                self.assertEqual(card["objective"], "Left in this area: resources 2" if name.startswith("stage_05") else None)

    def test_the_counters_agree_with_the_achievements_in_the_save(self):
        seen = set()
        for name, card in self.cards():
            _, flags = reader.unpack(HERE / "stages" / name / "flags.txt")
            progress = card["progress"]
            for ident, kinds in self.ACHIEVEMENTS.items():
                got = flags[ident + "AchievementData"]["acquired"]
                with self.subTest(stage=name, counters=kinds):
                    self.assertIs(got, all(progress[kind] == progress[f"{kind}_total"] for kind in kinds))
                seen.add((ident, got))
        self.assertEqual(len(seen), 10)         # four of the six are there both with and without it

    def test_both_formats_of_the_same_save_give_the_same_card(self):
        cards = [reader.read(HERE / "stages" / name) for name in ("stage_06_before_the_end", "crosscheck_new_format")]
        for card in cards:
            self.assertIn(Path(card.pop("source_path")).name, ("flags.txt", "flags.sav"))
            card.pop("observed_at")
        self.assertEqual(*cards)


if __name__ == "__main__":
    unittest.main()
