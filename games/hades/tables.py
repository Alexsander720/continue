"""Builds plugin/py_modules/ddsaves/data/hades.json from an installed Hades.

    python games/hades/tables.py "<library>/steamapps/common/Hades"

The scripts and the texts lie next to the game as plain text files. What is taken:
  places       the names of the regions; the save keeps their identifiers
  results      how the Security Log says where an escape attempt ended, and the rooms that end it this way
  weapons      the Infernal Arms, and the aspects by the trait each of them gives
  prophecies   the Fated List in its order: names, and the conditions the list ticks off
  keepsakes, companions, aspects, mirror    what has to be looked up in the save, one row per thing
  total        how many codex entries and river denizens there are
  word         other words of the game, and a few of our own

The script stops when the game counts something else than it did in version 1.38.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from supergiant_tables import Game  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/hades.json"
SCRIPTS = ("RoomData.lua", "RoomDataTartarus.lua", "RoomDataAsphodel.lua", "RoomDataElysium.lua", "RoomDataStyx.lua",
           "RoomDataSurface.lua", "RoomDataSecrets.lua", "QuestData.lua", "GiftData.lua", "TraitData.lua",
           "WeaponSets.lua", "WeaponUpgradeData.lua", "MetaUpgradeData.lua", "CodexData.lua", "FishingData.lua")
# QuestLogScreen.lua, ShowQuestProgress: the conditions a prophecy can have and where the save keeps the answer.
CHECKLISTS = {
    "RequiredTraitsTaken": "GameState.TraitsTaken",
    "RequiredTextLines": "TextLinesRecord",
    "RequiredPlayed": "SpeechRecord",
    "RequiredWeaponsUnlocked": "GameState.WeaponsUnlocked",
    "RequiredClearsWithWeapons": "GameState.TimesClearedWeapon",
    "RequiredClearedWithMetaUpgrades": "GameState.ClearedWithMetaUpgrades",
    "RequiredMinNPCInteractions": "GameState.NPCInteractions",
    "RequiredMinItemInteractions": "GameState.ItemInteractions",
    "RequiredKills": "GameState.EnemyKills",
    "RequiredEliteAttributeKills": "GameState.EnemyEliteAttributeKills",
    "RequiredMinRunsCleared": "GameState.TimesCleared",
    "RequiredNumCosmeticsMin": "GameState.CosmeticsAdded",
    "RequiredCodexEntriesMin": "codex",
}
STARTS_AT = {"RequiredNumCosmeticsMin": 7}   # the list shows how many were bought after the first seven
RESOURCES = {"darkness": ("MetaPoints", "MetaPoint"), "gemstones": ("Gems", "Gem"), "chthonic_keys": ("LockKeys", "LockKey"),
             "nectar": ("GiftPoints", "GiftPoint"), "ambrosia": ("SuperGiftPoints", "SuperGiftPoint"),
             "titan_blood": ("SuperLockKeys", "SuperLockKey"), "diamonds": ("SuperGems", "SuperGem")}
WORDS = {"attempt": "RunHistoryScreen_Num", "escaped": "RunHistoryScreen_Cleared", "weapon": "RunClearScreen_Header_Weapon",
         "best_time": "RunClearScreen_Header_RecordClearTime", "obols": "RoomRewardMoneyDrop", "heat": "RunHistoryScreen_ShrinePoints",
         "last_stands": "ExtraChance", "prophecies": "QuestLogScreen_Title", "codex": "Codex_Title", "keepsakes": "AwardMenu_Title",
         "arms": "WeaponUnlocks", "aspects": "GameStats_Aspects", "mirror": "MetaUpgradeMenu", "fish": "Codex_FishChapter"}
EXPECTED = {"prophecies": 55, "keepsakes": 25, "companions": 6, "aspects": 18, "mirror": 24, "arms": 6, "codex": 121, "fish": 18}


def words(en, ru, uk, de, es, pt, zh):
    return {"en": en, "ru": ru, "uk": uk, "de": de, "es": es, "pt-br": pt, "zh-cn": zh}


OWN = {
    "run_result": words(*["{attempt} {n}: {result}"] * 6, "{attempt} {n}：{result}"),
    "run_chamber": words(*["{attempt} {n}, {chamber}"] * 6, "{attempt} {n}，{chamber}"),
    "reward": words("A reward is waiting for the prophecy: {name}", "Награда за пророчество ждёт: {name}",
                    "Нагорода за пророцтво чекає: {name}", "Belohnung für die Prophezeiung wartet: {name}",
                    "La recompensa de la profecía te espera: {name}", "A recompensa da profecia espera: {name}",
                    "预言的奖励待领取：{name}"),
    "closest": words("Closest prophecy: {name}", "Ближайшее пророчество: {name}", "Найближче пророцтво: {name}",
                     "Fast erfüllte Prophezeiung: {name}", "Profecía más próxima: {name}", "Profecia mais próxima: {name}",
                     "最接近完成的预言：{name}"),
    "steps": words(*["{line}, {done} / {all}"] * 6, "{line}，{done} / {all}"),
    "open": words("Prophecy: {name}", "Пророчество: {name}", "Пророцтво: {name}", "Prophezeiung: {name}", "Profecía: {name}",
                  "Profecia: {name}", "预言：{name}"),
    "escapes": words("Escapes", "Успешные побеги", "Успішні втечі", "Gelungene Fluchten", "Huidas logradas", "Fugas bem-sucedidas",
                     "成功逃脱"),
    "petted": words("Cerberus petted", "Цербера погладили", "Погладжено Цербера", "Cerberus gestreichelt", "Caricias a Cerbero",
                    "Carinhos em Cérbero", "抚摸刻耳柏洛斯"),
    "companions": words("Companions", "Спутники", "Супутники", "Nothelfer", "Compañeros", "Companheiros", "伙伴"),
    "house": words("Collected in the House", "Собрано в Доме", "Зібрано в Домі", "Im Haus gesammelt", "Reunido en la Morada",
                   "Reunido na Casa", "圣殿收藏"),
    "resources": words("Resources", "Ресурсы", "Ресурси", "Ressourcen", "Recursos", "Recursos", "资源"),
}
# The game has no Ukrainian: names stay English, ordinary words are ours. "Пам'ятки" are the keepsakes of Hades II.
UKRAINIAN = {"attempt": "Спроба втечі", "escaped": "втеча вдалася", "weapon": "Зброя", "best_time": "Найкращий час",
             "heat": "Жар", "chamber": "зала {n}", "keepsakes": "Пам’ятки", "obols": "Оболи Харона"}
FAILED = "поразка, {place}"


def sentence(text):
    """In the middle of a line: "Slain by..." -> "slain by..."."""
    return {language: said[:1].lower() + said[1:] for language, said in text.items()}


def conditions(game, prophecy):
    """[where, names or {name: least} or number, where the counting starts?] for every kind of condition."""
    needs = []
    for kind, value in prophecy.items():
        if kind == "RequiredClearsWithWeapons":
            value = value["Names"]
        if isinstance(value, dict):
            value = [value[n] for n in sorted(value)] if all(isinstance(n, int) for n in value) else value
        needs.append([CHECKLISTS[kind], value, *([STARTS_AT[kind]] if kind in STARTS_AT else [])])
    return needs


def prophecies(game):
    """Three conversations of one prophecy count once: "..._B" has no name of its own and stands for "..._A"."""
    rows, quests = {}, game.table("QuestData")
    for ident in game.listed("QuestOrderData"):
        parent = quests[ident]["InheritFrom"][1]
        if parent in rows:
            rows[parent]["ids"].append(ident)
        else:
            needs = conditions(game, quests[ident]["CompleteGameStateRequirements"])
            rows[ident] = {"ids": [ident], "name": game.name(ident), "needs": [needs]}
    return list(rows.values())


def results(game):
    """The Security Log reads ResultText of the last room; a room without one of its own has that of its region."""
    rooms, said = {}, {}
    table = game.table("RoomData")
    secret = game.name("RunHistoryScreen_Missing")
    for room in table:
        ident, place = (game.inherited(table, room, field) for field in ("ResultText", "LocationText"))
        if room.startswith("Base") or ident not in game.texts["en"]:   # C_MiniBoss03 has no text and never opens
            continue
        rooms[room] = ident
        if ident not in said:
            text = game.name(ident)
            for language in text:      # the name the game hides is a word in capitals: "Slain by REDACTED beyond Styx"
                text[language] = text[language].replace(secret[language], "[%s]" % secret[language].lower())
            text["uk"] = FAILED.format(place=game.name(place)["en"])
            said[ident] = sentence(text)
    return {"rooms": {ident: sorted(room for room in rooms if rooms[room] == ident) for ident in said}, "results": said}


def lists(game):
    gifts, traits = game.table("GiftData"), game.table("TraitData")
    given = {"Keepsake": [], "Assist": []}
    for person, levels in gifts.items():
        for level in sorted(key for key in levels if isinstance(key, int)):
            gift = levels[level].get("Gift") if isinstance(levels[level], dict) else None
            slot = game.inherited(traits, gift, "Slot") if gift else None
            if slot in given:
                given[slot].append([person, level])
    weapons, aspects, names = {}, [], {}
    for weapon in game.listed("WeaponSets.HeroMeleeWeapons"):
        weapons[weapon] = game.name(weapon)
        upgrades = game.table("WeaponUpgradeData")[weapon]
        for index in sorted(upgrades):
            if not upgrades[index].get("StartsUnlocked"):    # the first aspect is the weapon itself
                aspects.append([weapon, index])
                names[upgrades[index]["TraitName"]] = game.name(upgrades[index]["TraitName"])
    mirror = [[row[side] for side in (1, 2)] for row in game.listed("MetaUpgradeOrder")]
    return {"weapons": weapons, "aspect_names": names, "aspects": aspects, "mirror": mirror,
            "keepsakes": given["Keepsake"], "companions": given["Assist"]}


def totals(game):
    codex = sum(len(chapter["Entries"]) for chapter in game.table("Codex").values() if isinstance(chapter, dict))
    fish = {fish["Name"] for biome in game.table("FishingData.BiomeFish").values() for catch in ("Good", "Perfect")
            for fish in game.lines(biome.get(catch))}
    return {"codex": codex, "fish": len(fish)}


def build(folder):
    game = Game(folder, SCRIPTS, ("HelpText",))
    rooms = game.table("RoomData")
    known = {game.inherited(rooms, room, "LocationText") for room in rooms} - {None}
    places = {"Location_Home": game.name("DeathArea"), **{place: game.name(place) for place in sorted(known)}}
    word = {key: game.name(ident) for key, ident in WORDS.items()}
    word["chamber"] = game.name("CurrentRunDepth", number="CurrentRun.RunDepthCache")
    for key, said in UKRAINIAN.items():
        word[key]["uk"] = said
    word["escaped"] = sentence(word["escaped"])
    word["attempt"] = {language: said.capitalize() for language, said in word["attempt"].items()}
    table = {"places": places, **results(game), **lists(game), "prophecies": prophecies(game),
             "resources": {key: [kept, game.name(ident)] for key, (kept, ident) in RESOURCES.items()}, "word": {**word, **OWN}}
    counted = {key: len(table[key]) for key in ("prophecies", "keepsakes", "companions", "aspects")}
    counted.update(totals(game), mirror=2 * len(table["mirror"]), arms=len(table["weapons"]))
    if counted != EXPECTED:
        raise SystemExit(f"the game counts something else now: {counted}")
    return {"_source": {"game": "Hades", **game.source()}, **table, "total": counted}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    table = build(Path(sys.argv[1]))
    OUT.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print(OUT.name, OUT.stat().st_size, "bytes;", {key: len(value) for key, value in table.items()})


if __name__ == "__main__":
    main()
