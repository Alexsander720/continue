"""Dead Cells: saves written here in the layout of today's game, the seven real ones of 2018, and the script that reads res.pak."""
import hashlib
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
from ddsaves import _hxbit, dead_cells as reader  # noqa: E402
from ddsaves._common import LANGUAGES, table  # noqa: E402
import tables  # noqa: E402

TABLE = table("dead_cells")

# The classes of the player and of the run in version 35 (build 2026-06-16), field by field, as the game describes them in its saves.
# i, f, b, s, l are a number, a fraction, yes or no, a text, a long number; ~ marks; # a value of an enumeration; @ an object;
# [x] a list; (k,v) a dictionary; {a:x} a set of fields; ? may be absent.
LAYOUT = """
User: flags:~ userId:i deathMoney:i deathCells:i bossRuneActivated:i tutorial:@tool.Tutorial counters:(s,i)
    story:@tool.StoryManager itemMeta:@tool.ItemMetaManager userStats:@UserStats activeMods:[l] heroSkin:s localAchievements:[#]
    meta:[@MetaProgress] metaItems:[s] npcs:(#,i) achievements:[#] deathItem:s heroHeadSkin:s consecutiveCompletedRuns:i
tool.GameData: gameSeed:i mainLevel:s uniq:i curRunId:i itemPermaId:i tierDistribution:@tool.TierDistribution stopGameTime:b
    gameTimeS:f gameTimePerLevel:[{id:s,t:f}] money:i heroInfection:f infectionTier:i legendaryMobBonus:f legendaryAltarBonus:f
    trapHitCount:i killCount:i maxKillCount:i corruptedHealingKillCount:i twitchNewVoteSystem:b twitchBans:(s,b)
    twitchBossUser:s twitchBossDisplayName:s twitchChicken:b twitchLevelsMods:b twitchCommunityScroll:b twitchChest:b
    twitchTalismanAffix:b twitchBoss:b _twitchMode:b isCustom:b cgData:@CustomGameData inventory:@tool.Inventory blueprints:[s]
    cells:i healings:i life:i maxLife:i tacticTier:i brutalityTier:i survivalTier:i curseCounter:i debt:i hasBankAppeared:b
    bankEntranceLevel:s bankReplacedLevel:s continueCount:i perkResetCount:i gameFlags:(s,i) currentIncentivizedLevel:s
    currentCursedLevel:s
tool.Tutorial: dones:(s,b)
tool.StoryManager: counters:(s,i) npcProgresses:(#,i) loreRoomRunIds:(s,i) visitedLoreRooms:(s,b) plannedLores:[i]
    storyDataVersion:i
tool.ItemMetaManager: _user:@User itemProgress:[@tool.ItemProgress] permanentItems:[s] forgeInvestedCells:(i,i)
UserStats: runs:i scoringRuns:i runsCompleted:i greaterQuantityGold:i greaterQuantityCell:i teleportation:i goldEarned:i
    goldSpent:i cellsEarned:i cellsSpent:i healUsed:i curseSurvived:i dailyRunWon:i lastDailyRunWon:s weaponBlueprintBring:i
    activeBlueprintBring:i perksBlueprintBring:i normalChestOpened:i cursedChestOpened:i secretPortalOpened:i
    challengeSucceded:i challengeFailed:i biomes:[@BiomeStat] perfectKillsChallSucceeded:i perfectKillsChallFailed:i
    timedDoorChallSucceeded:i timedDoorChallFailed:i monsters:[@MonsterStat] deathByTrap:i deathByTrapCL:i deathByFatalFall:i
    deathByInfection:i deathBySuicide:i cellsLost:i invalidCdb:b biomesTransitions:[{from:s,to:s}]
    bossRushData:@tool.bossRush.BossRushData speedrunData:@tool.SpeedrunData incentivizedBiomesStats:(s,f) statsDataVersion:i
MetaProgress: itemId:s investedCells:i isNew:b unlocked:b upgradeLevel:?i n:i done:b metaLevel:i
tool.TierDistribution: droppedDef:i droppedWeapon:i droppedActive:i
CustomGameData: customName:s numMaxPotions:i numSaveMoney:i numRecycling:i numForgeRefine:i cursedChestNumCurse:i numBossCells:i
    startingMoney:i mutationLimit:i colorless:b legendary:b unlimitedAmmo:b legendariesDisabled:b forgeUndergroundDisabled:b
    perkDisabled:b chargedObjectDisabled:b freeObjectDisabled:b oneShotProtectionDisabled:b affixesDisabled:b
    authorizeDoublons:b unlockFountain:b oldShopCategories:b curseHitOnePercent:b prctForge:[f] timerPermanent:i
    carriedInfection:i hasInfection:b hasInfectionForEasyDifficulties:b potionHealInfectionDisabled:b prctOfInfectedFood:f
    itemsLocked:[s] gpEnabled:[i] randomSkin:b randomSkinEveryLevel:b skinsLocked:[s] preset:i fixedSeed:i
    forcedLeftWeapon:{forgeLevel:i,id:s} forcedRightWeapon:{forgeLevel:i,id:s} forcedLeftSkill:{forgeLevel:i,id:s}
    forcedRightSkill:{forgeLevel:i,id:s} useCustomBindings:b hasLockedTooManyItems:b randomHead:b randomHeadEveryLevel:b
    headsLocked:[s]
tool.Inventory: items:[@tool.InventItem]
tool.ItemProgress: itemId:s investedCells:i isNew:b unlocked:b
BiomeStat: id:s reached:i
MonsterStat: id:s killed:i killedBy:i elites:i
tool.bossRush.BossRushData: unlockedGameMode:[{idx:i,unlock:b}] newGameMode:?i unlockCustomMode:b basement:i cap:i pant:i
    skirt:i skull:i top:i weapon:i material:i basementUnlock:[{idx:i,unlock:b}] capUnlock:[{idx:i,unlock:b}]
    pantUnlock:[{idx:i,unlock:b}] skirtUnlock:[{idx:i,unlock:b}] skullUnlock:[{idx:i,unlock:b}] topUnlock:[{idx:i,unlock:b}]
    weaponUnlock:[{idx:i,unlock:b}] materialUnlock:[{idx:i,unlock:b}]
tool.SpeedrunData: bestAnchoredTimePerLevel:[{id:s,t:f}] bestTimePerLevel:[{id:s,t:f}] runTimePerLevel:[{id:s,t:f}]
    anchoredRunLevelDelta:[{id:s,t:f}] runLevelDelta:[{id:s,t:f}] bestRunTime:[{bc:i,t:f}] previousLevelTime:f
tool.InventItem: kind:# pairedItem:@tool.InventItem posID:i _itemLevel:i affixes:[s] inactiveAffixes:[s] ammo:i permanentId:i
    altItem:@tool.InventItem overridedMoneyValue:?i
"""


# --- a writer of hxbit that shares nothing with the reader
def integer(value):
    return bytes([value]) if 0 <= value < 128 else b"\x80" + struct.pack("<i", value)


def text(value):
    return b"\0" if value is None else integer(len(value.encode()) + 1) + value.encode()


def parse_kind(source, at=0):
    mark = source[at]
    if mark in "ifbsl~#":
        return mark, at + 1
    if mark == "@":
        end = at + 1
        while end < len(source) and (source[end].isalnum() or source[end] == "."):
            end += 1
        return (mark, source[at + 1:end]), end
    if mark in "[?":
        inner, at = parse_kind(source, at + 1)
        return (mark, inner), at + (mark == "[")
    if mark == "(":
        key, at = parse_kind(source, at + 1)
        value, at = parse_kind(source, at + 1)
        return (mark, key, value), at + 1
    fields = []
    while source[at] != "}":
        colon = source.index(":", at)
        kind, end = parse_kind(source, colon + 1)
        fields.append((source[at + 1:colon], kind))
        at = end
    return (mark, fields), at + 1


def parse_layout(source):
    classes, name = {}, None
    for word in source.split():
        if word.endswith(":"):
            name = word[:-1]
            classes[name] = []
        else:
            field, _, kind = word.partition(":")
            classes[name].append((field, parse_kind(kind)[0]))
    return classes


CLASSES = parse_layout(LAYOUT)
TAGS = {"i": 1, "f": 2, "b": 3, "s": 4, "l": 16}


def describe(kind):
    mark = kind[0]
    if mark in TAGS:
        return bytes([TAGS[mark]])
    if mark == "~":
        return b"\x11\x07" + text("UserFlag")
    if mark == "#":
        return b"\x07" + text("AnyEnum")
    if mark == "@":
        return b"\x06" + text(kind[1])
    if mark == "(":
        return b"\x08" + describe(kind[1]) + describe(kind[2])
    if mark == "{":
        return b"\x0a" + integer(len(kind[1]) + 1) + b"".join(b"\x04" + text(name) + b"\0" + describe(inner) for name, inner in kind[1])
    return {"[": b"\x09", "?": b"\x0d"}[mark] + describe(kind[1])


class Writer:
    def __init__(self, classes=CLASSES, more=()):
        """`more` are ready descriptions {name: bytes} of classes that are never read."""
        self.classes, self.more, self.numbers = classes, dict(more), {}

    def head(self, *names):
        out = text("HXS") + b"\x01"
        for index, name in enumerate(names):
            out += text(name) + struct.pack(">HI", index, 0)
        body = b""
        for index, name in enumerate(names):
            fields = self.classes.get(name)
            body += integer(5000 + index) + (self.more[name] if fields is None else b"\x01" + self.names(field for field, _ in fields)
                                             + integer(len(fields) + 1) + b"".join(describe(kind) for _, kind in fields))
        return out + b"\0" + integer(len(body)) + body

    @staticmethod
    def names(values):
        values = list(values)
        return integer(len(values) + 1) + b"".join(map(text, values))

    def object(self, name, value):
        if value is None:
            return b"\0"
        if id(value) in self.numbers:
            return integer(self.numbers[id(value)])
        self.numbers[id(value)] = number = len(self.numbers) + 1
        return integer(number) + b"".join(self.value(kind, value.get(field)) for field, kind in self.classes[name])

    def value(self, kind, value):
        mark = kind[0]
        if mark in "i~#":
            return integer(value or 0)
        if mark in "fbl":
            return struct.pack({"f": "<f", "b": "<?", "l": "<q"}[mark], value or 0)
        if mark == "s":
            return text(value)
        if mark == "@":
            return self.object(kind[1], value)
        if mark == "?":
            return b"\0" if value is None else b"\x01" + self.value(kind[1], value)
        if value is None:
            return b"\0"
        if mark == "[":
            return integer(len(value) + 1) + b"".join(self.value(kind[1], item) for item in value)
        if mark == "(":
            return integer(len(value) + 1) + b"".join(self.value(kind[1], key) + self.value(kind[2], item) for key, item in value.items())
        bits, body, bit = 0, b"", 0
        for name, inner in kind[1]:
            if inner[0] not in "ifb":
                bits, bit = bits | (value.get(name) is not None) << bit, bit + 1
                if value.get(name) is None:
                    continue
            body += self.value(inner, value.get(name))
        return integer(bits + 1) + body


def user(runs=52, wins=3, kills=(700, 45), cells=2310, active=0, unlocked=(), revealed=(), permanent=(), reached=("PrisonStart",)):
    """A player; what stands in the save beside the numbers on the card is filled in too."""
    found = {}
    found.update(
        flags=5, userId=1234567, deathMoney=99, bossRuneActivated=active, heroSkin="PRIVATE", deathItem="PRIVATE",
        tutorial={"dones": {"jump": True}}, counters={"cakeEaten": 200}, activeMods=[2 ** 40], npcs={3: 1, 4: 7}, metaItems=[],
        story={"counters": {"a": 1}, "npcProgresses": {1: 2}, "loreRoomRunIds": {}, "visitedLoreRooms": {"x": True}, "plannedLores": [300]},
        meta=[{"itemId": "Old", "upgradeLevel": 2, "unlocked": True}, {"itemId": "Older"}], localAchievements=[1, 2], achievements=[],
        itemMeta={"_user": found, "permanentItems": list(permanent), "forgeInvestedCells": {1: 500},
                  "itemProgress": [{"itemId": id, "investedCells": 60, "unlocked": True} for id in unlocked]
                  + [{"itemId": id, "isNew": True} for id in revealed]},
        userStats={"runs": runs, "runsCompleted": wins, "cellsEarned": cells, "goldEarned": 400_000, "goldSpent": 300_000,
                   "lastDailyRunWon": "PRIVATE", "biomes": [{"id": id, "reached": 1} for id in reached] + [{"id": "Castle", "reached": 0}],
                   "monsters": [{"id": f"Mob{number}", "killed": killed, "elites": 1} for number, killed in enumerate(kills)],
                   "biomesTransitions": [{"from": "PrisonStart", "to": None}],
                   "bossRushData": {"unlockedGameMode": [{"idx": 1, "unlock": True}], "newGameMode": 3},
                   "speedrunData": {"bestRunTime": [{"bc": 0, "t": 1200.5}], "bestTimePerLevel": [{"id": "PrisonStart", "t": 61.25}]}})
    return found


def run(level="SewerShort", seconds=1118.4, gold=9120, custom=None):
    return {"gameSeed": 77, "mainLevel": level, "curRunId": 52, "tierDistribution": {"droppedDef": 1}, "gameTimeS": seconds,
            "gameTimePerLevel": [{"id": "PrisonStart", "t": 300.0}, {"t": 2.0}], "money": gold, "killCount": 200, "twitchBans": {"x": True},
            "twitchBossUser": "PRIVATE", "cgData": None if custom is None else {"customName": "PRIVATE", "numBossCells": custom},
            "inventory": {"items": []}, "cells": 40, "life": 100}


NAMES = [name for name in CLASSES]
HERO = b"\x01" + Writer.names(["any", "wild", "own"]) + b"\x04\x0e\x0f\x12"       # types that can be described but not read


def player_part(player):
    writer = Writer()
    return writer.head(*NAMES) + writer.object("User", player)


def game_part(state):
    """pr.Game as far as its first field; what follows is not hxbit at all."""
    writer = Writer({**CLASSES, "pr.Game": [("data", ("@", "tool.GameData")), ("hero", ("@", "en.Hero"))]}, {"en.Hero": HERO})
    return writer.head("pr.Game", "en.Hero", *NAMES) + writer.object("pr.Game", {"data": state})[:-1] + b"\xff" * 500


def run_part(player, state):
    writer = Writer()
    return writer.head(*NAMES) + writer.object("User", player) + writer.object("tool.GameData", state)


def envelope(parts, mask=None, more=b""):
    """The file around the parts; `parts` go by their number in tool.SaveContent."""
    data = b"".join(struct.pack("<I", len(part)) + part for _, part in sorted(parts.items())) + more
    mask = sum(1 << number for number in parts) | 0x40 if mask is None else mask
    return sealed(b"\xde\xad\xce\x11\x01" + bytes(20) + b"\x35" * 20 + b"2026-06-16" + struct.pack("<I", mask) + zlib.compress(data))


def sealed(raw):
    raw = raw[:5] + bytes(20) + raw[25:]
    return raw[:5] + hashlib.sha1(raw).digest() + raw[25:]


def save(player=None, live=None, entrance=None, addons=0):
    """0 the player, 1 the game as it stands, 2 the run at the entrance to the level, 3 the date, 7 the version, 8 the add-ons."""
    player = player or user()
    parts = {0: player_part(player), 3: struct.pack("<d", 1.75e9), 7: struct.pack("<f", 35.0)}
    if addons is not None:
        parts[8] = struct.pack("<i", addons)
    if live:
        parts[1] = game_part(live)
    if entrance:
        parts[2] = run_part(player, entrance)
    return envelope(parts)


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "user_0.dat"
        language = patch.dict(os.environ, CONTINUE_LANG="en")
        language.start()
        self.addCleanup(language.stop)

    def card(self, raw=None, **parts):
        self.path.write_bytes(save(**parts) if raw is None else raw)
        return reader.read(self.path)

    def shown(self, card):
        """{id: value} of the single facts and of the cells of the row."""
        cells = {cell["key"]: cell["value"] for fact in card["facts"] for group in fact.get("groups", ()) for cell in group["people"]}
        return {fact["id"]: fact["value"] for fact in card["facts"] if "value" in fact} | cells

    def refused(self, card):
        self.assertEqual((card["facts"], card.get("proven"), card.get("source_path")), ([], None, None))


class Run(Case):
    def test_the_run_in_progress(self):
        card = self.card(player=user(active=2), live=run())
        self.assertEqual((card["place"], card["chapter"], card["objective"]), ("Toxic Sewers", "2 Boss Stem Cells activated", None))
        shown = self.shown(card)
        self.assertEqual({key: shown[key] for key in ("runs", "wins", "run_time", "gold", "kills_total", "cells_earned")},
                         {"runs": "52", "wins": "3", "run_time": "19 min", "gold": "9,120", "kills_total": "745", "cells_earned": "2,310"})
        self.assertTrue({"place", "chapter", "gold", "run_time"} <= set(card["proven"]))

    def test_the_live_state_goes_before_the_entrance(self):
        card = self.card(live=run(gold=500), entrance=run(gold=100, seconds=60))
        self.assertEqual((card["progress"]["gold"], card["progress"]["run_time"]), (500, 1118))
        card = self.card(entrance=run("T_Bridge", gold=100, seconds=60))
        self.assertEqual((card["place"], card["progress"]["gold"]), ("Passage to the Black Bridge", 100))

    def test_no_run(self):
        card = self.card(player=user(active=3))
        self.assertEqual((card["place"], card["chapter"]), (None, None))
        self.assertFalse({"place", "chapter", "gold", "run_time"} & set(card["proven"]))
        self.assertEqual(self.shown(card)["runs"], "52")

    def test_a_level_of_another_mode_has_no_name(self):
        card = self.card(live=run("BossRushRoom"))
        self.assertIsNone(card["place"])
        self.assertNotIn("place", card["proven"])

    def test_boss_cells_of_the_run(self):
        lines = {active: self.card(player=user(active=active), live=run())["chapter"] for active in (0, 1, 5)}
        self.assertEqual(lines, {0: None, 1: "1 Boss Stem Cell activated", 5: "5 Boss Stem Cells activated"})
        # the custom mode has its own number; -1 there means "as in a usual run"
        self.assertEqual([self.card(player=user(active=2), live=run(custom=own))["chapter"] for own in (4, 0, -1)],
                         ["4 Boss Stem Cells activated", None, "2 Boss Stem Cells activated"])

    def test_a_run_that_cannot_be_read_does_not_hide_the_player(self):
        card = self.card(envelope({0: player_part(user()), 1: b"another kind of game", 8: bytes(4)}))
        self.assertIsNone(card["place"])
        self.assertEqual(self.shown(card)["runs"], "52")

    def test_seven_languages(self):
        self.path.write_bytes(save(user(active=1), live=run("StiltVillage")))
        lines = {}
        for code in LANGUAGES:
            with patch.dict(os.environ, CONTINUE_LANG=code):
                card = reader.read(self.path)
            lines[code] = card["place"], card["chapter"]
            self.assertEqual([fact["id"] for fact in card["facts"]],
                             ["runs", "wins", "run_time", "gold", "kills_total", "cells_earned", "collections"])
        self.assertEqual(lines, {
            "en": ("Stilt Village", "1 Boss Stem Cell activated"),
            "ru": ("Деревня на сваях", "Активирована стволовая клетка босса: 1"),
            "uk": ("Stilt Village", "Активовано стовбурові клітини боса: 1"),
            "de": ("Ufersiedlung", "1 Boss-Stammzelle aktiviert"),
            "es": ("Pueblo de Pilotes", "1 célula troncal de jefe activada"),
            "pt-br": ("Aldeia de Palafitas", "1 Célula-tronco de Chefe ativada"),
            "zh-cn": (TABLE["levels"]["StiltVillage"]["zh-cn"], "1 个Boss起源细胞已激活")})


class Collections(Case):
    def test_a_new_player(self):
        card = self.card(player=user(runs=1, wins=0, kills=(), cells=0))
        self.assertEqual(self.shown(card), {
            "runs": "1", "wins": "0", "kills_total": "0", "cells_earned": "0", "runes": "0/9", "boss_cells": "0/4", "biomes": "1/20",
            "weapons": "10/90", "skills": "5/44", "mutations": "11/56", "outfits": "6/86"})

    def test_only_what_is_unlocked_counts(self):
        """The Collector knows a blueprint (revealed) long before it is paid for; old mutations are not in the game any more."""
        shown = self.shown(self.card(player=user(unlocked=("BleedCrit", "P_Cooldown", "PrisonerJavelinSnake"), revealed=("Bow1",))))
        self.assertEqual((shown["weapons"], shown["mutations"], shown["outfits"]), ("11/90", "11/56", "6/86"))

    def test_runes_and_boss_cells(self):
        keys = ("LadderKey", "TeleportKey", "RichterDashKey", "BossRune1", "BossRune2", "Healing1")
        shown = self.shown(self.card(player=user(permanent=keys)))
        self.assertEqual((shown["runes"], shown["boss_cells"]), ("2/9", "2/4"))

    def test_biomes_without_passages(self):
        places = ("PrisonStart", "T_Courtyard", "PrisonCourtyard", "S_PrisonStart", "Bank", "BoatDock")
        self.assertEqual(self.shown(self.card(player=user(reached=places)))["biomes"], "3/20")

    def test_add_ons(self):
        found = user(reached=("PrisonStart", "Swamp", "DookuCastle", "DookuCastleHard"), permanent=("BossRune5",))
        # the save says which add-ons there are, bit by bit
        totals = {mask: self.shown(self.card(player=found, addons=mask)) for mask in (0, 1, 2, 16, 31)}
        self.assertEqual({mask: shown["biomes"] for mask, shown in totals.items()},
                         {0: "1/20", 1: "1/24", 2: "2/23", 16: "2/24", 31: "3/37"})      # Dracula's Castle has two versions
        self.assertEqual({mask: shown["boss_cells"] for mask, shown in totals.items()},
                         {0: "0/4", 1: "1/5", 2: "0/4", 16: "0/4", 31: "1/5"})
        self.assertEqual([totals[31][kind].split("/")[1] for kind in ("weapons", "skills", "mutations", "outfits")],
                         ["122", "56", "56", "150"])
        # an older one does not: then those count of which something is found
        self.assertEqual(self.shown(self.card(player=found, addons=None))["biomes"], "3/31")

    def test_nothing_private(self):
        card = json.dumps(self.card(live=run(custom=2)))
        for word in ("PRIVATE", "1234567", "Mob0"):
            self.assertNotIn(word, card)


class Damage(Case):
    def test_a_wrong_checksum(self):
        whole = save(live=run())
        rng = random.Random(588650)
        for at in [0, 4, 5, 24, 25, 45, 55, 58, 59, len(whole) - 1] + [rng.randrange(len(whole)) for _ in range(60)]:
            broken = bytearray(whole)
            broken[at] ^= 1 << rng.randrange(8)
            self.refused(self.card(bytes(broken)))
        for end in (*range(0, 64), *range(64, len(whole), 97)):
            self.refused(self.card(whole[:end]))

    def test_damage_under_a_right_checksum(self):
        """A card or nothing, never a crash and never a number below zero."""
        rng, good = random.Random(35), player_part(user(active=2))
        shown = 0
        for _ in range(400):
            part = bytearray(good)
            for _ in range(rng.choice((1, 1, 2, 5))):
                part[rng.randrange(len(part))] = rng.randrange(256)
            card = self.card(envelope({0: bytes(part[:rng.choice((len(part), rng.randrange(len(part))))])}))
            shown += bool(card["facts"])
            self.assertTrue(all(value >= 0 for value in card["progress"].values()))
        self.assertGreater(shown, 20)

    def test_the_parts_must_fit_the_mask(self):
        player = {0: player_part(user())}
        self.refused(self.card(envelope(player, mask=0b11)))        # a part is missing
        self.refused(self.card(envelope(player, more=b"left")))     # something is left over
        self.refused(self.card(envelope({3: bytes(8)})))            # no player at all
        # a newer game may add a part of its own behind the known ones
        self.assertEqual(self.shown(self.card(envelope(player, mask=0b10_0000_0001, more=b"new")))["runs"], "52")

    def test_limits(self):
        for fields in ({"runs": -1}, {"wins": -5}, {"cells": -1}, {"kills": (3, -9)}):
            self.refused(self.card(player=user(**fields)))
        with patch.object(reader, "MAX_UNPACKED", 1000):
            self.refused(self.card())
        with patch.object(reader, "MAX_BYTES", 100):
            self.refused(self.card())
        deep = text("HXS") + b"\x01" + text("User") + bytes(6) + b"\0"
        lists, fields = b"\x01\x01\x02" + text("a") + b"\x02" + b"\x09" * 200 + b"\x01", b"\x01\x01" + integer(2 ** 31 - 1)
        for body in (lists, fields):        # a list of lists of lists and so on; two billion fields
            self.refused(self.card(envelope({0: deep + integer(len(body)) + body})))


class Format(unittest.TestCase):
    def head(self, *fields, final=b"\x01"):
        """One class A with the given fields: (name, description)."""
        body = b"\x05" + final + Writer.names(name for name, _ in fields) + integer(len(fields) + 1) + b"".join(kind for _, kind in fields)
        return text("HXS") + b"\x01" + text("A") + struct.pack(">HI", 7, 0) + b"\0" + integer(len(body)) + body

    def test_every_kind_of_value(self):
        fields = [("bytes", b"\x05"), ("vector", b"\x0c\x01"), ("alias", b"\x0b\x04"), ("same", b"\x06" + text("A"))]
        raw = self.head(*fields) + b"\x01" + b"\x03ab" + b"\x03\x05\x06" + text("name") + b"\x01"
        found = _hxbit.Reader(raw)
        value = found.object("A")
        found.end()
        self.assertEqual((value["bytes"], value["vector"], value["alias"]), (b"ab", [5, 6], "name"))
        self.assertIs(value["same"], value)

    def test_a_class_with_heirs_names_the_real_one(self):
        raw = self.head(("x", b"\x01"), final=b"\0") + b"\x01" + struct.pack(">H", 7) + b"\x2a"
        self.assertEqual(_hxbit.Reader(raw).object("A"), {"x": 42})

    def test_what_cannot_be_read_is_refused(self):
        for kind in (b"\x0e", b"\x0f", b"\x12"):       # unknown, dynamic, struct
            found = _hxbit.Reader(self.head(("x", kind)) + b"\x01\x01")
            with self.assertRaises(ValueError):
                found.object("A")
        for raw in (b"", text("HXS") + b"\x02", text("ABC") + b"\x01", self.head(("x", b"\x13")), self.head(("x", b"\x01"))[:-1]):
            with self.assertRaises(ValueError):
                _hxbit.Reader(raw)
        found = _hxbit.Reader(self.head(("x", b"\x01")) + b"\0")
        with self.assertRaises(ValueError):
            found.part("A", "A", "x")       # there is no such object


class Discovery(Case):
    def test_files_and_folders(self):
        self.path.write_bytes(save())
        self.assertEqual(reader.find(self.path), self.path)
        self.assertEqual(reader.find(self.root), self.path)
        game = self.root / "Dead Cells"
        (game / "save").mkdir(parents=True)
        slot = game / "save/user_3.dat"
        slot.write_bytes(save())
        self.assertEqual(reader.find(game), slot)
        for name in ("user_0.dat.bak", "user_x.dat", "options.dat"):
            (self.root / name).write_bytes(b"")
            self.assertIsNone(reader.find(self.root / name))
        self.assertEqual(reader.find(self.root), self.path)

    def test_the_slot_saved_last(self):
        for number, age in ((0, 300), (1, 10), (2, 200)):
            path = self.root / f"user_{number}.dat"
            path.write_bytes(save())
            os.utime(path, (1_700_000_000 - age,) * 2)
        self.assertEqual(reader.find(self.root).name, "user_1.dat")

    def test_the_folder_of_the_game_and_the_cloud(self):
        game = self.root / "Dead Cells"
        (game / "save").mkdir(parents=True)
        self.path.write_bytes(save())
        with (patch.object(reader, "game_dirs", return_value=[game]),
              patch.object(reader, "steam_userdata", return_value=[self.root]) as cloud):
            self.assertEqual(reader.find(), self.path)
        cloud.assert_called_once_with(588650, "remote")
        with patch.object(reader, "game_dirs", return_value=[]), patch.object(reader, "steam_userdata", return_value=[]):
            self.assertIn("not found", reader.read()["reason"])


class Tables(unittest.TestCase):
    """A small res.pak and data.cdb made here."""

    def item(self, id, group, drops=False, cost=0, addon=None, marks=()):
        return {"id": id, "group": group, "droppable": drops, "cellCost": cost, "tags": [{"tag": mark} for mark in marks] + [{}],
                **({"dlc": addon} if addon else {})}

    def sheets(self):
        def level(id, name, group=0, flags=0, addon=None):
            return {"id": id, "name": name, "group": group, "flagsProps": {"metaFlags": flags}, **({"dlc": addon} if addon else {})}
        return {
            "item": [self.item("Sword", 4, True, 30), self.item("Shield", 6, True), self.item("OffHand", 4, False, 30),
                     self.item("Trap", 0, True, 0, "Purple", ("NeedManualUnlock",)), self.item("P_Old", 12, False, 10, None, ("Deprecated",)),
                     self.item("LadderKey", 9, marks=("MetaKey",)), self.item("RichterDashKey", 9, marks=("MetaKey",)),
                     self.item("BossRune5", 9, addon="RiseOfTheGiant", marks=("BossRune",)), self.item("Classic", 13), self.item("Boss", 13),
                     self.item("Unreal", 13, marks=("NotRealItem",))],
            "skin": [{"item": "Classic", "group": 1}, {"item": "Unreal", "group": 1}, {"item": "Boss", "group": 0}],
            "level": [level("Start", "Départ"), level("Pier", "Quai", flags=4), level("Castle", "Château", addon="Purple"),
                      level("CastleHard", "Château", flags=16, addon="Purple"), level("T_Castle", "Passage", 1), level("Test", "Essai", 2)]}

    def words(self):
        keys = {key: key for key, _ in tables.WORDS.values()} | {"Départ": "Start.", "Quai": "Pier", "Château": "Castle", "Passage": "Path"}
        return {code: keys for code in tables.LANGUAGES}

    def test_the_rules(self):
        table = tables.build(self.sheets(), self.words())
        self.assertEqual(table["lists"], {
            "runes": {"": ["LadderKey"]}, "boss_cells": {"RiseOfTheGiant": ["BossRune5"]}, "biomes": {"": ["Start"], "Purple": ["Castle"]},
            "weapons": {"": ["Sword", "Shield"]}, "skills": {"Purple": ["Trap"]}, "mutations": {}, "outfits": {"": ["Classic"]}})
        self.assertEqual((table["twins"], table["free"]), ({"CastleHard": "Castle"}, ["Classic", "Shield"]))
        self.assertEqual({id: names["en"] for id, names in table["levels"].items()},
                         {"Start": "Start", "Pier": "Pier", "Castle": "Castle", "CastleHard": "Castle", "T_Castle": "Path"})
        self.assertEqual(table["word"]["run_time"]["en"], "Temps total de la partie")
        self.assertEqual(table["word"]["active_one"]["de"], "{} Cellule Souche de Boss activée")
        self.assertEqual((table["word"]["progress"]["en"], table["word"]["progress"]["uk"]), ("Progression", "Прогрес"))

    def test_the_archive(self):
        def leaf(name, at, raw):
            return bytes([len(name)]) + name.encode() + b"\0" + struct.pack("<iiI", at, len(raw), 0)
        for version, extra in ((0, b""), (1, bytes(64))):
            tree = (b"\0\x01" + struct.pack("<i", 2) + leaf("a.txt", 0, b"first")
                    + b"\x04lang\x01" + struct.pack("<i", 1) + leaf("b", 5, b"second"))
            head = b"PAK" + bytes([version]) + struct.pack("<ii", 12 + len(extra) + len(tree) + 4, 11)
            raw = head + extra + tree + b"DATAfirstsecond"
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "res.pak"
                path.write_bytes(raw)
                self.assertEqual(tables.members(path, ["lang/b", "a.txt"]), {"lang/b": b"second", "a.txt": b"first"})

    def test_the_texts(self):
        pairs = [("Armes", "Weapons"), ("Général", "Загальне")]
        for order in "<>":
            table, body = [], b""
            for text_ in (pair[side] for side in (0, 1) for pair in pairs):
                table.append((len(text_.encode()), 28 + 32 + len(body)))
                body += text_.encode() + b"\0"
            index = b"".join(struct.pack(order + "2I", *row) for row in table)
            self.assertEqual(tables.texts(struct.pack(order + "7I", 0x950412DE, 0, 2, 28, 44, 0, 0) + index + body), dict(pairs))


STAGES = [HERE / f"stages/stage_0{number}/user_0.dat" for number in range(1, 8)]
# runs, seconds and gold of the run, enemies, cells; runes, biomes, weapons, skills, mutations
GOLDEN = [(5, 0, 0, 729, 164, 2, 7, 11, 5, 13), (8, 0, 6000, 1141, 282, 3, 7, 11, 5, 13), (12, 68, 6982, 1906, 501, 3, 8, 14, 5, 13),
          (21, 0, 3165, 2878, 785, 4, 8, 14, 5, 13), (26, 0, 2060, 3449, 947, 4, 8, 14, 6, 13), (34, 0, 6000, 4891, 1374, 4, 8, 16, 8, 13),
          (38, 0, 1813, 5859, 1623, 4, 8, 17, 8, 14)]
# The first nine numbers of UserStats: runs, scoringRuns, runsCompleted, most gold, most cells, teleports, gold earned, gold spent, cells.
FIRST = [(5, 1, 0, 15402, 33, 8, 48634, 34290, 164), (8, 1, 0, 78174, 34, 26, 144951, 79344, 282),
         (12, 1, 0, 78174, 35, 61, 190858, 121428, 501), (21, 1, 0, 78174, 37, 92, 252865, 172678, 785),
         (26, 1, 0, 78174, 37, 112, 287184, 208102, 947),
         (34, 1, 0, 78174, 49, 158, 380998, 273440, 1374), (38, 1, 0, 78174, 49, 187, 450896, 339062, 1623)]


@unittest.skipUnless(all(path.is_file() for path in STAGES), "the saves of the stages stay on the maintainer's machine")
class RealSaves(Case):
    def test_the_seven_stages(self):
        keys = ("runs", "run_time", "gold", "kills_total", "cells_earned", "runes", "biomes", "weapons", "skills", "mutations")
        for path, golden, first in zip(STAGES, GOLDEN, FIRST):
            with self.subTest(path.parent.name):
                raw = path.read_bytes()
                card = reader.read(path)
                self.assertEqual(tuple(card["progress"][key] for key in keys), golden)
                self.assertEqual((card["place"], card["chapter"]), ("Prisoners' Quarters", None))
                # found without the reader: nine of the numbers stand in a row, once in the part of the player
                data = zlib.decompress(raw[59:])
                player = data[4:4 + struct.unpack_from("<I", data)[0]]
                self.assertEqual(player.count(b"".join(map(integer, first))), 1)
                self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
