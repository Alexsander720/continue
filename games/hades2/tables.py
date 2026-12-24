"""Builds plugin/py_modules/ddsaves/data/hades2.json from an installed Hades II.

    python games/hades2/tables.py "<library>/steamapps/common/Hades II"

The scripts and the texts lie next to the game as plain text files. What is taken:
  places        the names of the regions; the save keeps their identifiers
  results       how the page "Past Deeds" says where a night ended, and the rooms that end it this way
  pins          everything a Forget-Me-Not can be put on: its name and what it costs
  names         weapons, aspects, incantations, arcana cards, trials and resources, by identifier
  prophecies    the Fated List in its order: names, conditions, and what to do where the game says it
  collections   what has to be looked up in the save, and where
  word          other words of the game, and a few of our own

The script stops when the game counts something else than it did in version 1.0.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from supergiant_tables import Game, sentence, words  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/hades2.json"
SCRIPTS = ("RunData.lua", "DeathLoopData.lua", "RoomData.lua", "RoomDataAnomaly.lua", "RoomDataC.lua",
           "RoomDataChaos.lua", "RoomDataDream.lua", "RoomDataF.lua", "RoomDataG.lua", "RoomDataH.lua", "RoomDataI.lua",
           "RoomDataN.lua", "RoomDataO.lua", "RoomDataP.lua", "RoomDataQ.lua", "NarrativeData.lua", "QuestData.lua",
           "WorldUpgradeData.lua", "GhostAdminData_Items.lua", "WeaponSets.lua", "WeaponShopData.lua", "WeaponUpgradeData.lua",
           "MetaUpgradeData.lua", "KeepsakeData.lua", "FamiliarData.lua", "CodexData.lua", "BountyData.lua", "ResourceData.lua",
           "TraitData.lua", "TraitData_Keepsake.lua")
TEXTS = ("HelpText", "ScreenText", "ShellText", "TraitText")
RESOURCES = {"bones": "MetaCurrency", "ashes": "MetaCardPointsCommon", "psyche": "MemPointsCommon", "moon_dust": "CardUpgradePoints",
             "nightmare": "WeaponPointsRare", "nectar": "GiftPoints", "ambrosia": "SuperGiftPoints", "kudos": "CosmeticsPoints"}
WORDS = {"cleared": "RunHistoryScreen_Cleared", "trial_cleared": "RunHistoryScreenResult_BountyCleared",
         "trial_failed": "RunHistoryScreenResult_BountyFailed", "weapon": "RunHistoryScreen_Weapon",
         "victories": "WeaponUpgradeScreen_Clears", "record": "RunClearScreen_ClearTimeRecord",
         "underworld": "BountyBoard_UnderworldRun", "surface": "BountyBoard_SurfaceRun", "magick": "Mana", "crowns": "Money",
         "last_stands": "ExtraChanceAlt", "fear": "ShrinePoints", "prophecies": "QuestLogScreen_Title",
         "incantations": "WorldUpgradeScreen_Critical", "arcana": "CardPlural", "grasp": "MetaUpgradeCardLimit_Upgrade",
         "arms": "GameStats_Weapons", "aspects": "GameStats_Aspects", "keepsakes": "AwardMenu_Title",
         "familiars": "GameStats_Familiars", "codex": "Codex", "fish": "Codex_FishChapter", "trials": "BountyIntro"}
EXPECTED = {"prophecies": 89, "incantations": 88, "arcana": 25, "grasp": 30, "arms": 6, "aspects": 18, "keepsakes": 33,
            "familiars": 5, "codex": 168, "fish": 27, "trials": 34, "bonds": 33}
OWN = {
    "run_result": words(*["{night}: {result}"] * 6, "{night}：{result}"),
    "run_place": words(*["{night}, {chamber}"] * 6, "{night}，{chamber}"),
    "of_trial": words(*["{night}, {trial}"] * 6, "{night}，{trial}"),
    "of_route": words(*["{word}: {route}"] * 6, "{word}：{route}"),
    "pin": words("Forget-Me-Not: {name}", "Отслеживается: {name}", "Нагадування: {name}", "Vergissmeinnicht: {name}",
                 "Nomeolvides: {name}", "Lembrete: {name}", "勿忘我：{name}"),
    "pin_ready": words("Everything is gathered for: {name}", "Всё собрано: {name}", "Усе зібрано: {name}",
                       "Alles beisammen für: {name}", "Todo reunido para: {name}", "Tudo reunido para: {name}", "材料已集齐：{name}"),
    "ranked": words(*["{name}, {rank}"] * 6, "{name}，{rank}"),
    "steps": words(*["{line}, {done} / {all}"] * 6, "{line}，{done} / {all}"),
    "needs": words(*["{line}, {name} {done} / {all}"] * 6, "{line}，{name} {done} / {all}"),
    "reward": words("A reward is waiting for the prophecy: {name}", "Награда за пророчество ждёт: {name}",
                    "Нагорода за пророцтво чекає: {name}", "Belohnung für die Prophezeiung wartet: {name}",
                    "La recompensa del augurio te espera: {name}", "A recompensa da profecia espera: {name}",
                    "预言的奖励待领取：{name}"),
    "closest": words("Closest prophecy: {name}", "Ближайшее пророчество: {name}", "Найближче пророцтво: {name}",
                     "Fast erfüllte Prophezeiung: {name}", "Augurio más próximo: {name}", "Profecia mais próxima: {name}",
                     "最接近完成的预言：{name}"),
    "open": words("Prophecy: {name}", "Пророчество: {name}", "Пророцтво: {name}", "Prophezeiung: {name}", "Augurio: {name}",
                  "Profecia: {name}", "预言：{name}"),
    "petted": words("Frinos petted", "Фриноса погладили", "Погладжено Фріноса", "Frinos gestreichelt", "Caricias a Frinos",
                    "Carinhos em Frinos", "抚摸弗利诺斯"),
    "bonds": words("Bonds forged", "Узы скреплены", "Узи скріплено", "Geschmiedete Bande", "Vínculos forjados", "Laços forjados",
                   "结成羁绊"),
    "collected": words("Collected at the Crossroads", "Собрано на Распутье", "Зібрано на Роздоріжжі", "An der Wegkreuzung gesammelt",
                       "Reunido en Las Encrucijadas", "Reunido na Encruzilhada", "三岔路口收藏"),
    "resources": words("Resources", "Ресурсы", "Ресурси", "Ressourcen", "Recursos", "Recursos", "资源"),
}


def listed(game, names):
    """A list, or the name of one: "GameData.AllDuoBoons", "ScreenData.GhostAdmin.ItemCategories[1]"."""
    if isinstance(names, str):
        path, _, number = names.partition("[")
        names = game.table(path)[int(number.rstrip("]"))] if number else game.table(path)
    return game.lines(names)


def condition(game, row):
    """[where, names or number, how many of the names are enough?], the form of ddsaves/_supergiant.py."""
    where = game.lines(row.get("Path") or row["PathTrue"])
    if where[0] != "GameState":
        raise ValueError(where)
    if "PathTrue" in row:
        return [".".join(where[:-1]), where[-1:]]
    if "HasAll" in row:
        return [".".join(where), listed(game, row["HasAll"])]
    if "HasAny" in row:
        return [".".join(where), listed(game, row["HasAny"]), 1]
    if "CountOf" in row:
        return [".".join(where), listed(game, row["CountOf"]), int(row["Value"])]
    return [".".join(where), int(row["Value"])]


def said(game, ident):
    """A text without pictures inside, or None."""
    text = game.texts["en"].get(ident, {}).get("DisplayName", "")
    return game.name(ident) if text and "{!" not in text.removeprefix("{!Icons.QuestProgressIncomplete}") else None


def prophecies(game):
    rows, quests = [], game.table("QuestData")
    for ident in game.listed("QuestOrderData"):
        quest = quests[ident]
        asked = quest["CompleteGameStateRequirements"]
        ways = [game.lines(way) for way in game.lines(asked.get("OrRequirements"))] or [game.lines(asked)]
        needs = [[condition(game, row) for row in way] for way in ways]
        row = {"ids": [ident], "name": game.name(ident), "needs": needs}
        single = needs[0][0][1] if len(needs) == len(needs[0]) == 1 else None
        what = quest.get("CustomIncompleteString") or (single[0] if isinstance(single, list) and len(single) == 1 else None)
        if what and said(game, what):     # one thing to do, and the game says which: "Rouse Hypnos from His Slumber"
            row["what"] = said(game, what)
        rows.append(row)
    return rows


def results(game):
    """The page reads ResultText of the last room, and DreamResultText for a walk through Oblivion."""
    rooms, known, table = {}, {}, game.table("RoomData")
    for room in table:
        ident = game.inherited(table, room, "ResultText")
        if ident and not room.startswith(("Base", "_")):
            rooms.setdefault(ident, []).append(room)
            for text in (ident, game.inherited(table, room, "DreamResultText")):
                if text and text not in known:
                    known[text] = sentence(game.name(text))
    return {"rooms": {ident: sorted(names) for ident, names in rooms.items()}, "results": known}


def places(game):
    rooms = game.table("RoomData")
    known = {game.inherited(rooms, room, field) for room in rooms for field in ("SaveProfileLocationText", "DreamSaveProfileLocationText")}
    home = game.field("HubRoomData.BaseHub.SaveProfileLocationText")
    return {place: game.name(place) for place in [home, *sorted(known - {None, home})]}


def pins(game):
    """{identifier: [the key of its name, its rank or 0, {resource: how many}]} for every shop with a Forget-Me-Not."""
    rows = {}
    for ident in (*listed(game, "ScreenData.GhostAdmin.ItemCategories[1]"), *listed(game, "ScreenData.GhostAdmin.ItemCategories[2]")):
        rows[ident] = [ident, 0, game.table("WorldUpgradeData")[ident]["Cost"]]
    for ident, row in game.table("WeaponShopItemData").items():
        if row.get("Cost"):
            rows[ident] = [row.get("TraitUpgrade") or ident, int(ident[-1]) if "TraitUpgrade" in row else 0, row["Cost"]]
    for card in cards(game):
        row = game.table("MetaUpgradeCardData")[card]
        rows[card] = [card, 0, row["ResourceCost"]]
        for level, cost in game.inherited(game.table("MetaUpgradeCardData"), card, "UpgradeResourceCost").items():
            rows[f"{card}{level}"] = [card, 0, cost]
    for level, row in game.table("MetaUpgradeCostData.MetaUpgradeLevelData").items():
        rows[f"MetaUpgradeLevelData{level}"] = ["MetaUpgradeCardLimit_Upgrade", 0, row["ResourceCost"]]
    return {ident: [name, rank, {resource: int(count) for resource, count in cost.items()}] for ident, (name, rank, cost) in rows.items()}


def cards(game):
    return [game.lines(row["PathTrue"])[2] for row in game.lines(game.table("QuestData.QuestUnlockAllCards.CompleteGameStateRequirements"))]


def collections(game):
    """{counter: [where, names, the field of a name that has to be true?]}"""
    fish = next(tab for tab in game.listed("ScreenData.InventoryScreen.ItemCategories") if tab["Name"] == "InventoryScreen_FishTab")
    return {
        "incantations": ["GameState.WorldUpgradesAdded", listed(game, "ScreenData.GhostAdmin.ItemCategories[1]")],
        "arcana": ["GameState.MetaUpgradeState", cards(game), "Unlocked"],
        "arms": ["GameState.WeaponsUnlocked", game.listed("WeaponSets.HeroPrimaryWeapons")],
        "aspects": ["GameState.WeaponsUnlocked", game.listed("GameData.AllWeaponAspects")],
        "keepsakes": ["GameState.GiftPresentation", game.listed("ScreenData.KeepsakeRack.ItemOrder")],
        "familiars": ["GameState.FamiliarsUnlocked", listed(game, game.lines(game.table("QuestData.QuestRecruitFamiliars.CompleteGameStateRequirements"))[0]["CountOf"])],
        "fish": ["GameState.FishCaught", game.lines(fish)],
        "trials": ["GameState.PackagedBountyClears", listed(game, "ScreenData.BountyBoard.ItemCategories[1]")],
        "bonds": ["GameState.TextLinesRecord", game.listed("GameData.AllBondForgedEvents")],
    }


def night(game):
    """"Night {n}" out of the title of a night, beside which the game puts the picture of the route."""
    said = {}
    for language in game.texts:
        text = game.raw("RunHistoryScreen_RunName", language).replace("{$TempTextData.RunNum}", "{n}")
        text = text.replace("{$TempTextData.RouteName}", "").replace("()", "")
        said[language] = " ".join(text.split()).strip(" –—-")
    return said


def build(folder):
    game = Game(folder, SCRIPTS, TEXTS)
    kept, priced = collections(game), pins(game)
    names = {name for name, _, _ in priced.values()} | {resource for _, _, cost in priced.values() for resource in cost}
    names |= set(kept["arms"][1]) | set(kept["trials"][1]) | set(RESOURCES.values())
    free = game.table("ScreenData.WeaponUpgradeScreen.FreeUnlocks")
    shop = game.table("WeaponShopItemData")
    word = {key: {language: text.rstrip(":：") for language, text in game.name(ident).items()} for key, ident in WORDS.items()}
    for key in ("cleared", "trial_cleared", "trial_failed"):
        word[key] = sentence(word[key], noun=key == "cleared")
    word["chamber"] = {language: text.replace(": ", " ") for language, text in
                       game.name("CurrentRunDepth", number="CurrentRun.RunDepthCache").items()}
    word["night"] = night(game)
    limits = game.table("MetaUpgradeCostData")
    table = {
        "places": places(game), **results(game),
        "names": {ident: game.name(shop.get(ident, {}).get("HelpTextId") or ident) for ident in sorted(names)},
        "ranks": {rank: sentence(game.name(ident), noun=True) for rank, ident in game.table("TraitRarityData.AspectRarityText").items() if rank > 1},
        "free_aspects": {weapon: free[weapon] for weapon in kept["arms"][1]},
        "pins": priced, "prophecies": prophecies(game), "collections": kept,
        "resources": RESOURCES, "word": {**word, **OWN}}
    counted = {"prophecies": len(table["prophecies"]), **{key: len(names) for key, (_, names, *_) in kept.items()},
               "codex": sum(len(chapter["Entries"]) for chapter in game.table("CodexData").values()),
               "grasp": limits["StartingMetaUpgradeLimit"] + sum(int(row["CostIncrease"]) for row in limits["MetaUpgradeLevelData"].values())}
    if counted != EXPECTED:
        raise SystemExit(f"the game counts something else now: {counted}")
    return {"_source": {"game": "Hades II", **game.source()}, **table, "total": counted}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    table = build(Path(sys.argv[1]))
    OUT.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print(OUT.name, OUT.stat().st_size, "bytes;", {key: len(value) for key, value in table.items()})


if __name__ == "__main__":
    main()
