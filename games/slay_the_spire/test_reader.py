"""Slay the Spire: profiles made here file by file, and the numbers of real saves."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import slay_the_spire as reader  # noqa: E402

STAGES = Path(__file__).parent / "stages"
TABLE = json.loads((ROOT / "plugin/py_modules/ddsaves/data/slay_the_spire.json").read_text(encoding="utf-8"))
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
ROOM = "com.megacrit.cardcrawl.rooms."


def a_run(**fields):
    return {"level_name": "TheCity", "act_num": 2, "floor_num": 23, "current_room": ROOM + "MonsterRoomElite", "post_combat": False,
            "boss": "Automaton", "current_health": 15, "max_health": 72, "gold": 1088, "ascension_level": 2, "is_ascension_mode": True,
            "is_daily": False, "is_trial": False, "is_final_act_on": True, "has_emerald_key": True, "has_ruby_key": False,
            "has_sapphire_key": False, "save_date": 1730064546134, **fields}


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        before = os.environ.get("CONTINUE_LANG")
        self.addCleanup(lambda: os.environ.pop("CONTINUE_LANG", None) if before is None else os.environ.update(CONTINUE_LANG=before))
        os.environ["CONTINUE_LANG"] = "en"

    def put(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def card(self):
        card = reader.read(self.root)
        return card, {fact["id"]: fact for fact in card["facts"]}

    def test_a_run(self):
        self.put("saves/WATCHER.autosave", a_run())
        card, facts = self.card()
        self.assertEqual((card["place"], card["chapter"], card["objective"]),
                         ("Act 2 - The City", "The Watcher - Floor 23", "Boss: Bronze Automaton"))
        self.assertEqual({key: fact["value"] for key, fact in facts.items()},
                         {"room": "Elite", "hit_points": "15 / 72", "gold": "1,088", "ascension": "2", "keys": "1 / 3"})
        self.assertEqual(facts["room"]["picture"], "elite")
        self.assertEqual(card["unproven"], [])

    def test_the_file_of_the_game_is_a_little_scrambled(self):
        plain = json.dumps(a_run()).encode()
        (self.root / "saves").mkdir()
        (self.root / "saves/WATCHER.autosave").write_bytes(base64.b64encode(bytes(b ^ b"key"[i % 3] for i, b in enumerate(plain))))
        self.assertEqual(self.card()[0]["place"], "Act 2 - The City")

    def test_every_room_has_a_name_and_a_picture(self):
        pictures = json.loads((ROOT / "plugin/assets/game_icons/manifest.json").read_text(encoding="utf-8"))["646570"]
        self.assertEqual(reader.ROOMS.keys(), TABLE["room"].keys())
        for room, picture in reader.ROOMS.items():
            with self.subTest(room):
                self.put("saves/WATCHER.autosave", a_run(current_room=ROOM + room))
                self.assertEqual(self.card()[1]["room"]["value"], TABLE["room"][room]["en"])
                self.assertTrue((ROOT / "plugin/assets/game_icons" / pictures[picture]).is_file())

    def test_a_beaten_boss_is_not_a_goal(self):
        for fields in ({"current_room": ROOM + "TreasureRoomBoss"}, {"current_room": ROOM + "MonsterRoomBoss", "post_combat": True},
                       {"boss": "a boss of some mod"}, {"boss": None}):
            with self.subTest(fields):
                self.put("saves/WATCHER.autosave", a_run(**fields))
                self.assertIsNone(self.card()[0]["objective"])
        self.put("saves/WATCHER.autosave", a_run(current_room=ROOM + "MonsterRoomBoss"))
        self.assertEqual(self.card()[0]["objective"], "Boss: Bronze Automaton")

    def test_daily_and_custom_runs_say_so(self):
        self.put("saves/WATCHER.autosave", a_run(is_daily=True))
        self.assertEqual(self.card()[0]["chapter"], "The Watcher - Daily Climb - Floor 23")
        self.put("saves/WATCHER.autosave", a_run(is_trial=True))
        self.assertEqual(self.card()[0]["chapter"], "The Watcher - Custom - Floor 23")

    def test_what_a_beginner_has_not_met_is_left_out(self):
        self.put("saves/IRONCLAD.autosave", a_run(ascension_level=0, is_ascension_mode=False, is_final_act_on=False))
        self.put("preferences/STSDataVagabond", {"TOTAL_FLOORS": "11"})
        card, facts = self.card()
        self.assertEqual(list(facts), ["room", "hit_points", "gold", "wins"])
        self.assertEqual(facts["wins"]["value"], "0")   # the plugin leaves zeros out of every card

    def test_the_newest_run_by_the_clock_of_the_game(self):
        self.put("saves/IRONCLAD.autosave", a_run(save_date=1730064546135, floor_num=5))
        old = self.put("saves/WATCHER.autosave", a_run())
        os.utime(old, (4_000_000_000, 4_000_000_000))   # downloaded from the cloud later
        self.assertEqual(self.card()[0]["chapter"], "The Ironclad - Floor 5")

    def test_only_the_profile_in_use(self):
        self.put("preferences/STSSaveSlots", {"DEFAULT_SLOT": "1", "PROFILE_NAME": "First", "1_PROFILE_NAME": "Second",
                                              "COMPLETION": "88.0", "1_COMPLETION": "12.34"})
        self.put("saves/WATCHER.autosave", a_run())
        self.put("preferences/STSDataWatcher", {"WIN_COUNT": "50", "ASCENSION_LEVEL": "20"})
        self.put("preferences/1_STSDataWatcher", {"WIN_COUNT": "3", "ASCENSION_LEVEL": "3"})
        self.put("runs/WATCHER/1700000000.run", {"victory": True, "floor_reached": 57})
        self.put("runs/1_DEFECT/1600000000.run", {"victory": False, "floor_reached": 8, "killed_by": "Lagavulin"})
        card, facts = self.card()
        self.assertEqual((card["place"], card["chapter"]), ("The Defect", "Slain on Floor 8 by Lagavulin"))
        self.assertEqual((facts["wins"]["value"], facts["completion"]["value"]), ("3", "12.3%"))
        self.assertNotIn("Second", json.dumps(card))

    def test_how_the_last_run_ended(self):
        self.put("preferences/STSDataWatcher", {"WIN_COUNT": "1"})
        self.put("runs/WATCHER/1700000000.run", {"victory": True, "floor_reached": 51})
        self.assertEqual(self.card()[0]["chapter"], "Victory!")
        self.put("runs/DEFECT/1700000001.run", {"victory": False, "floor_reached": 23, "killed_by": "Slavers"})
        self.assertEqual(self.card()[0]["chapter"], "Slain on Floor 23 by Taskmaster")   # the name the game gives this fight
        self.put("runs/IRONCLAD/19700.run", {"victory": False, "floor_reached": 3})   # a daily run: the number of the day
        card = self.card()[0]
        self.assertEqual((card["place"], card["chapter"]), ("The Ironclad", "Abandoned Run on Floor 3"))
        self.put("runs/IRONCLAD/19701.run", {"victory": False, "floor_reached": 9, "killed_by": "a monster of some mod"})
        self.assertEqual((self.card()[0]["place"], self.card()[0]["chapter"]), ("The Ironclad", None))

    def test_the_profile(self):
        self.put("preferences/STSDataVagabond", {"WIN_COUNT": "5", "ASCENSION_LEVEL": "6"})
        self.put("preferences/STSDataTheSilent", {"WIN_COUNT": "70", "ASCENSION_LEVEL": "21"})
        self.put("preferences/STSDataDefect", {"WIN_COUNT": "0", "ASCENSION_LEVEL": "0"})
        self.put("preferences/STSSaveSlots", {"DEFAULT_SLOT": "0", "COMPLETION": "0.4"})
        self.put("preferences/STSSeenCards", {**dict.fromkeys(TABLE["cards"][:7], "1"), TABLE["cards"][8]: "0", "mod:Card": "1"})
        self.put("preferences/STSSeenRelics", dict.fromkeys(TABLE["relics"], "1"))
        card, facts = self.card()
        self.assertEqual([facts["wins"]["value"], "completion" in facts], ["75", False])
        rows = {key: [(cell["name"], cell["value"]) for cell in facts[key]["groups"][0]["people"]] for key in ("unlocked_ascension", "compendium")}
        self.assertEqual(rows["unlocked_ascension"], [("The Ironclad", "6/20"), ("The Silent", "20/20")])
        self.assertEqual(rows["compendium"], [("Cards", "7/370"), ("Relics", "178/178")])

    def test_broken_files_cost_only_what_they_hold(self):
        self.put("preferences/STSDataWatcher", {"WIN_COUNT": "4", "ASCENSION_LEVEL": "4"})
        for name in ("saves/WATCHER.autosave", "preferences/STSSaveSlots", "preferences/STSSeenCards", "preferences/STSDataDefect",
                     "runs/WATCHER/1700000000.run"):
            for broken in ("", "{", "[]", "not base64 at all", '{"level_name": []}', '{"level_name": 5, "DEFAULT_SLOT": {}, "WIN_COUNT": []}'):
                with self.subTest(name=name, broken=broken):
                    path = self.root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(broken, encoding="utf-8")
                    self.assertEqual(self.card()[1]["wins"]["value"], "4")
                    path.unlink()

    def test_nothing_to_show(self):
        self.assertEqual(self.card()[0]["facts"], [])
        (self.root / "WATCHER.autosave").write_text("{", encoding="utf-8")
        self.assertIsNone(reader.read(self.root / "WATCHER.autosave")["place"])

    def test_every_text_exists_in_every_language(self):
        def leaves(value, path=""):
            if isinstance(value, dict) and "en" in value:
                yield path, value
            elif isinstance(value, dict):
                for key, item in value.items():
                    yield from leaves(item, f"{path}/{key}")
        texts = list(leaves(TABLE))
        self.assertGreater(len(texts), 90)
        for path, value in texts:
            self.assertEqual([code for code in LANGUAGES if not value.get(code)], [], path)
            for code, text in value.items():
                self.assertEqual(text.count("{0}"), value["en"].count("{0}"), (path, code))
        self.put("saves/WATCHER.autosave", a_run())
        for code, title, sub, goal in (("ru", "Акт 2 - Город", "Созерцающая - Уровень 23", "Босс: Бронзовый Автоматон"),
                                       ("uk", "Акт 2 - Місто", "Споглядаюча - Поверх 23", "Князь: Бронзовий Робіт"),
                                       ("de", "2. Akt - Die Stadt", "Die Seherin - Ebene 23", "Boss: Bronze-Automaton"),
                                       ("zh-cn", "第二阶段 - 城市", "观者 - 第23层", "Boss: 铜制机械人偶")):
            with self.subTest(code):
                os.environ["CONTINUE_LANG"] = code
                card = self.card()[0]
                self.assertEqual((card["place"], card["chapter"], card["objective"]), (title, sub, goal))


GOLDEN = [
    # stage, hero, floor, room, HP, gold, ascension, keys, victories, unlocked levels in the order Ironclad, Silent, Defect, Watcher
    ("stage_01_watcher_act1", "WATCHER", 4, "ShopRoom", (69, 72), 233, 1, 0, 10, (4, 1, 4, 1)),
    ("stage_02_watcher_act3", "WATCHER", 49, "RestRoom", (63, 98), 384, 1, 1, 10, (4, 1, 4, 1)),
    ("stage_03_watcher_next_run", "WATCHER", 3, "MonsterRoom", (72, 72), 117, 2, 0, 11, (4, 1, 4, 2)),
    ("stage_04_watcher_act2", "WATCHER", 23, "MonsterRoomElite", (15, 72), 88, 2, 1, 11, (4, 1, 4, 2)),
    ("stage_05_silent_act3", "THE_SILENT", 50, "MonsterRoomBoss", (84, 84), 163, 3, 3, 15, (5, 3, 4, 3)),
]


@unittest.skipUnless(all((STAGES / row[0]).is_dir() for row in GOLDEN), "the saves stay on the maintainer's computer")
class RealSaveTests(unittest.TestCase):
    def test_the_run_and_the_profile(self):
        for name, hero, floor, room, health, gold, ascension, keys, wins, levels in GOLDEN:
            with self.subTest(name):
                p = reader.read(STAGES / name)["progress"]
                self.assertEqual((p["hero"], p["floor"], p["room"], (p["hit_points"], p["hit_points_total"]), p["gold"], p["ascension"],
                                  p["keys"], p["wins"]), (hero, floor, room, health, gold, ascension, keys, wins))
                self.assertEqual(tuple(p[key.lower()] for key in reader.HEROES), levels)

    def test_a_profile_without_a_run(self):
        card = reader.read(STAGES / "cross_profile_2025")
        self.assertEqual((card["place"], card["progress"]["wins"]), (None, 20))

    def test_a_beginner_and_a_profile_that_has_seen_everything(self):
        some, everything = (reader.read(STAGES / name)["progress"] for name in ("cross_owner", "cross_lost_run"))
        self.assertEqual([some[key] for key in ("cards", "cards_total", "relics", "relics_total")], [23, 370, 10, 178])
        self.assertEqual((everything["cards"], everything["relics"]), (370, 178))


if __name__ == "__main__":
    unittest.main()
