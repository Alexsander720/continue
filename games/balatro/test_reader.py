"""Balatro: the card of a run, of the pause between runs, and what a damaged save may not do."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves import balatro
from ddsaves.balatro import _amount, _score, decode_jkr, parse_lua, read

STAGES = Path(__file__).resolve().parent / "stages"
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")


def lua(value) -> str:
    if isinstance(value, dict):
        return "{" + ",".join((f"[{key}]=" if type(key) is int else f'["{key}"]=') + lua(item) for key, item in value.items()) + "}"
    if isinstance(value, bool):
        return "true" if value else "false"
    return f'"{value}"' if isinstance(value, str) else repr(value)


def pack(value) -> bytes:
    encoder = zlib.compressobj(wbits=-15)
    return encoder.compress(("return " + lua(value)).encode("utf-8")) + encoder.flush()


def profile(**more) -> dict:
    return {"name": "REDACTED", "career_stats": {"c_wins": 7, "c_rounds": 1210}, "high_scores": {"furthest_ante": {"amt": 12}},
            "MEMORY": {"deck": "Blue Deck", "stake": 3},
            "progress": {"discovered": {"tally": 200, "of": 340}, "challenges": {"tally": 20, "of": 20},
                         "joker_stickers": {"tally": 1050, "of": 1200}, "deck_stakes": {"tally": 0, "of": 120}}, **more}


def run(*, ante=2, facing="bl_mouth", chips=1600, states=("Defeated", "Defeated", "Current"), **game) -> dict:
    return {"STATE": 1, "BACK": {"key": "b_red"}, "BLIND": {"config_blind": facing or "", "chips": chips},
            "cardAreas": {"jokers": {"config": {"card_limit": 5}, "cards": {1: {"a": 1}, 2: {"a": 1}}}},
            "GAME": {"round": 6, "win_ante": 8, "dollars": 31, "stake": 1, "modifiers": {"scaling": 1}, "facing_blind": bool(facing),
                     "starting_params": {"ante_scaling": 1}, "current_round": {"hands_left": 3},
                     "round_resets": {"ante": ante, "blind_ante": ante, "blind_states": dict(zip(("Small", "Big", "Boss"), states)),
                                      "blind_choices": {"Small": "bl_small", "Big": "bl_big", "Boss": "bl_mouth"}}, **game}}


class Card(unittest.TestCase):
    def card(self, saved=None, language="en", data=None):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, CONTINUE_LANG=language):
            slot = Path(folder) / "2"
            slot.mkdir()
            (Path(folder) / "settings.jkr").write_bytes(pack({"profile": 2}))
            (slot / "profile.jkr").write_bytes(pack(data or profile()))
            if saved is not None:
                (slot / "save.jkr").write_bytes(saved if isinstance(saved, bytes) else pack(saved))
            return read(folder)

    def lines(self, card):
        return card["place"], card["chapter"], card["objective"]

    def facts(self, card):
        return {fact["id"]: fact.get("value") for fact in card["facts"]}

    def test_a_run_says_where_you_are_and_what_to_beat(self):
        card = self.card(run())
        self.assertEqual(self.lines(card), ("Ante 2/8", "The Mouth", "Score at least 1,600"))
        self.assertEqual(self.facts(card), {"deck": "Red Deck", "stake": "White Stake", "money": "$31", "jokers": "2 / 5",
                                            "hands": "3", "wins": "7", "progress": None})
        self.assertNotIn("REDACTED", str(card))

    def test_the_card_speaks_every_language_and_ukrainian_keeps_the_names_of_the_game(self):
        places = {language: self.lines(self.card(run(), language)) for language in LANGUAGES}
        self.assertEqual(places["ru"], ("Анте 2/8", "Пасть", "Наберите минимум 1\u00a0600 очков"))
        self.assertEqual(places["uk"][:2], ("Анте 2/8", "The Mouth"))
        for language, lines in places.items():
            self.assertTrue(all(lines), language)
            if language not in ("ru", "uk"):
                self.assertNotRegex(" ".join(lines), "[а-яА-Я]")

    def test_a_deck_and_a_stake_have_pictures_of_their_own(self):
        card = self.card({**run(stake=8), "BACK": {"key": "b_blue"}})
        self.assertEqual({f["id"]: f["picture"] for f in card["facts"] if "picture" in f}, {"deck": "b_blue", "stake": "stake_8"})
        table = json.loads((ROOT / "plugin/py_modules/ddsaves/data/balatro.json").read_text(encoding="utf-8"))
        pictures = json.loads((ROOT / "plugin/assets/game_icons/manifest.json").read_text(encoding="utf-8"))["2379780"]
        for key in [*table["deck"], *(f"stake_{n + 1}" for n in range(len(table["stake"])))]:
            self.assertTrue((ROOT / "plugin/assets/game_icons" / pictures[key]).is_file(), key)

    def test_the_counters_are_those_of_the_profile_page(self):
        group = self.card()["facts"][-1]["groups"][0]
        self.assertEqual([(cell["name"], cell["done"], cell["total"]) for cell in group["people"]],
                         [("Collection", 200, 340), ("Challenges", 20, 20), ("Joker Stickers", 1050, 1200), ("Deck Stake Wins", 0, 120)])

    def test_between_rounds_the_next_blind_and_its_score_are_counted(self):
        for states, name, goal in ((("Select", "Upcoming", "Upcoming"), "Small Blind", "800"),
                                   (("Defeated", "Select", "Upcoming"), "Big Blind", "1,200"),
                                   (("Skipped", "Defeated", "Select"), "The Mouth", "1,600")):
            card = self.card(run(facing=None, chips=0, states=states))
            self.assertEqual(self.lines(card), ("Ante 2/8", name, f"Score at least {goal}"))
            self.assertNotIn("hands", self.facts(card))

    def test_a_beaten_boss_opens_the_next_ante(self):
        saved = run(ante=9, facing=None, states=("Defeated", "Defeated", "Defeated"))
        saved["BLIND"] = {"config_blind": "bl_mouth", "chips": 100000}
        saved["GAME"]["round_resets"]["blind_ante"] = 8
        self.assertEqual(self.lines(self.card(saved)), ("Ante 9", "Small Blind", "Score at least 110,000"))

    def test_plasma_deck_doubles_the_score(self):
        card = self.card(run(facing=None, states=("Select", "Upcoming", "Upcoming"), starting_params={"ante_scaling": 2}))
        self.assertEqual(card["objective"], "Score at least 1,600")

    def test_scores_of_endless_mode_are_those_of_the_game(self):
        # Printed by the game's own get_blind_amount and number_format.
        for scaling, ante, factor, shown in ((1, 0, 1, "100"), (1, 8, 2, "100,000"), (1, 9, 1, "110,000"), (1, 10, 1.5, "840,000"),
                                             (2, 9, 2, "460,000"), (3, 12, 1, "1,200,000,000"), (2, 16, 4, "6.800e21"), (1, 38, 4, "1.800e289")):
            self.assertEqual(_score(_amount(ante, scaling) * factor), shown, (scaling, ante, factor))
        card = self.card(run(ante=60, facing=None, states=("Select", "Upcoming", "Upcoming")))
        self.assertEqual(self.lines(card), ("Ante 60", "Small Blind", None))   # beyond the numbers of the game

    def test_a_challenge_replaces_deck_and_stake(self):
        facts = self.facts(self.card(run(challenge="c_omelette_1")))
        self.assertEqual(facts["challenge"], "The Omelette")
        self.assertFalse({"deck", "stake"} & facts.keys())

    def test_debt_is_written_before_the_dollar(self):
        self.assertEqual(self.facts(self.card(run(dollars=-20)))["money"], "-$20")

    def test_between_runs_the_card_shows_the_deck_picked_next(self):
        card = self.card()
        self.assertEqual(self.lines(card), ("Blue Deck", "Green Stake", None))
        self.assertEqual(self.facts(card), {"wins": "7", "ante": "12", "rounds": "1,210", "progress": None})

    def test_a_new_or_old_profile_has_no_invented_lines(self):
        self.assertEqual(self.lines(self.card(data=profile(career_stats={}))), (None, None, None))
        old = profile()
        del old["progress"], old["MEMORY"]
        card = self.card(data=old)
        self.assertEqual((self.lines(card), [fact["id"] for fact in card["facts"] if not fact.get("groups")]),
                         ((None, None, None), ["wins", "ante", "rounds"]))

    def test_a_damaged_run_leaves_the_profile(self):
        broken = run()
        del broken["GAME"]["round_resets"]["ante"]
        for saved in (b"\0garbage", broken, pack({"GAME": 5}), pack(run()).rstrip(b"\0")[:-9]):
            self.assertEqual(self.lines(self.card(saved)), ("Blue Deck", "Green Stake", None))


class File(unittest.TestCase):
    def test_lua_is_data_and_never_runs(self):
        for bad in (b'return os.execute("x")', b"return {a=function() end}", b"return {a=1+2}", b"return {a=1,a=2}",
                    b"return {[true]=1}", b"return {a=1e999}", b"return {} extra"):
            with self.assertRaises(ValueError):
                parse_lua(bad)
        with self.assertRaises(ValueError):
            decode_jkr(zlib.compress(b"return {}"))   # a zlib header is not raw DEFLATE

    def test_one_of_several_profiles_is_never_guessed(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(read(folder)["facts"], [])
            for slot in ("1", "2"):
                (Path(folder) / slot).mkdir()
                (Path(folder) / slot / "profile.jkr").write_bytes(pack(profile()))
            self.assertEqual(read(folder)["facts"], [])

    def test_windows_and_proton_folders_are_found(self):
        with tempfile.TemporaryDirectory() as folder:
            for base, env, proton in ((Path(folder) / "a", {"APPDATA": str(Path(folder) / "a")}, []),
                                      (Path(folder) / "b/AppData/Roaming", {"APPDATA": ""}, [Path(folder) / "b"])):
                (base / "Balatro/1").mkdir(parents=True)
                (base / "Balatro/1/profile.jkr").write_bytes(pack(profile()))
                with mock.patch.dict(os.environ, env), mock.patch.object(balatro, "proton_user", return_value=proton):
                    self.assertEqual(read()["progress"]["wins"], 7)


@unittest.skipUnless((STAGES / "lab_03_red_a1_Small/profile.jkr").is_file(), "the saves stay on the author's machine")
class Stages(unittest.TestCase):
    LINES = {
        "lab_01_menu": (None, None, None),
        "lab_02_red_select": ("Ante 1/8", "Small Blind", "Score at least 300"),
        "lab_05_red_a1_shop_after_Small": ("Ante 1/8", "Big Blind", "Score at least 450"),
        "lab_11_red_a1_Boss": ("Ante 1/8", "The Psychic", "Score at least 600"),
        "lab_34_blue_a4_Boss": ("Ante 4/8", "The Manacle", "Score at least 16,000"),
        "lab_43_blue_won": ("Ante 9", "Small Blind", "Score at least 230,000"),
        "lab_47_challenge_a1_Boss": ("Ante 1/8", "The Manacle", "Score at least 600"),
        "lab_78_lost": ("Ghost Deck", "Red Stake", None),
        "stage_03": ("Ghost Deck", "White Stake", None),
        "crosscheck_owner": ("Anaglyph Deck", "Orange Stake", None),
    }

    def test_cards_of_real_saves(self):
        with mock.patch.dict(os.environ, CONTINUE_LANG="en"):
            for name, lines in self.LINES.items():
                with self.subTest(name):
                    card = read(STAGES / name)
                    self.assertEqual((card["place"], card["chapter"], card["objective"]), lines)

    def test_the_public_profile_grows(self):
        progress = [read(STAGES / f"stage_0{n}")["progress"] for n in (1, 2, 3)]
        self.assertEqual([(p["wins"], p["rounds"], p["collection"]) for p in progress], [(3, 389, 267), (4, 414, 274), (4, 434, 277)])


if __name__ == "__main__":
    unittest.main()
