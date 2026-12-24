"""Builds plugin/py_modules/ddsaves/data/crash_bandicoot.json from an installed Crash Bandicoot N. Sane Trilogy.

    python games/crash_bandicoot/tables.py "<library>/steamapps/common/Crash Bandicoot - N Sane Trilogy"

tools/alchemy.py reads the archives of the game; none of them is encrypted. What is taken:
  parts    the three games as the game itself calls them
  levels   every level and boss by the code its file starts with (l101, b101): the name; what lies there to be collected;
           the times of the relics; the hint of the loading screen when it speaks about a gem or a crystal, with its goal
  words    a few general words of our own; the game knows neither Russian, Ukrainian, Portuguese nor Chinese

Which gem lies where is written on the map of the island and on the portals of the two warp rooms. The script stops
when the game has another number of anything than its own achievements ask for.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from alchemy import Archive, Objects  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/crash_bandicoot.json"
LANGUAGES = ("en", "de", "es")
CODE = re.compile(r"/([lb][123]\d\d)_[^/]*$", re.I)
# EZoneCollectibleType of the game's scripts; the same numbers are the bits of a save
GEMS = {1: "gem_clear", 2: "gem_blue", 3: "gem_green", 4: "gem_purple", 5: "gem_red", 6: "gem_yellow", 7: "gem_orange",
        8: "gem_clear_2"}
COLORED = tuple(GEMS[bit] for bit in range(2, 8))
# maps of the three hubs: the object that stands for a level, and where it keeps the bit of the gem
SPOTS = {"1": (r"crash1/l100_hub/l100_hub\.igz$", r"_(l1\d\d)_.*CommonCrash1HubMapSpot$", 136),
         "2": (r"crash2/l200_hub/l200_hub_(floor0\d|secretwarproom)\.igz$", r"(l2\d\d).*CommonC2WarpRoomLevelPortal$", 400),
         "3": (r"crash3/l300_hub/l300_hub\.igz$", r"CommonC3HubPortalButton\d*$", 108)}
KEY = r"/common_collectible_key_spawned_c\.igz$"
SECRET = 16         # the flag of a level that lies outside the warp rooms; every other level of parts 2 and 3 has a crystal
SMALL = re.compile(r"(?<=\s)(?:To|Or|Of|The)(?=\s)")
EXPECTED = {"1": {"levels": 27, "crystals": 0, "gems": 27, "colored": 6, "keys": 2, "bosses": 6},
            "2": {"levels": 27, "crystals": 25, "gems": 42, "colored": 5, "keys": 0, "bosses": 5},
            "3": {"levels": 31, "crystals": 25, "gems": 47, "colored": 5, "keys": 0, "bosses": 5}}
# the hint speaks about: a gem of another level, all of the colored ones, the crystal, the box gem, the other gem here
HINTS = ((r"earning the (\w+) Gem elsewhere", lambda found, gems: "gem_" + found[1].lower()),
         (r"all of the Colored Gems", lambda found, gems: "colored"),
         (r"earn the Power Crystal", lambda found, gems: "crystal"),
         (r"Break all of the Boxes", lambda found, gems: "gem_clear"),
         (r"special Gem|Death (?:Route|Platform)", lambda found, gems: gems[-1]))
WORDS = {
    "on_level": {"en": "On this level", "ru": "На этом уровне", "uk": "На цьому рівні", "de": "In diesem Level",
                 "es": "En este nivel", "pt-br": "Nesta fase", "zh-cn": "本关"},
    "colored": {"en": "Colored Gems", "ru": "Цветные самоцветы", "uk": "Кольорові самоцвіти", "de": "Farbedelsteine",
                "es": "Gemas de colores", "pt-br": "Gemas coloridas", "zh-cn": "彩色宝石"},
    "trilogy": {"en": "The rest of the trilogy", "ru": "Другие части трилогии", "uk": "Інші частини трилогії",
                "de": "Die anderen Teile", "es": "El resto de la trilogía", "pt-br": "O resto da trilogia",
                "zh-cn": "三部曲其他作品"},
    "boss_ahead": {"en": "Next boss", "ru": "Следующий босс", "uk": "Наступний бос", "de": "Nächster Boss",
                   "es": "Próximo jefe", "pt-br": "Próximo chefe", "zh-cn": "下一个首领"},
    "best_time": {"en": "Best time", "ru": "Лучшее время", "uk": "Найкращий час", "de": "Bestzeit", "es": "Mejor tiempo",
                  "pt-br": "Melhor tempo", "zh-cn": "最佳时间"},
    "stages": {"en": "Levels", "ru": "Уровни", "uk": "Рівні", "de": "Level", "es": "Niveles", "pt-br": "Fases",
               "zh-cn": "关卡"},
    "bosses": {"en": "Bosses", "ru": "Боссы", "uk": "Боси", "de": "Bosse", "es": "Jefes", "pt-br": "Chefes", "zh-cn": "首领"},
    "keys": {"en": "Keys", "ru": "Ключи", "uk": "Ключі", "de": "Schlüssel", "es": "Llaves", "pt-br": "Chaves",
             "zh-cn": "钥匙"},
    "key": {"en": "Key", "ru": "Ключ", "uk": "Ключ", "de": "Schlüssel", "es": "Llave", "pt-br": "Chave", "zh-cn": "钥匙"},
    "crystal": {"en": "Power Crystal", "ru": "Кристалл силы", "uk": "Кристал сили", "de": "Energiekristall",
                "es": "Cristal de poder", "pt-br": "Cristal de energia", "zh-cn": "能量水晶"},
    "gem_clear": {"en": "Clear Gem", "ru": "Прозрачный самоцвет", "uk": "Прозорий самоцвіт", "de": "Klarer Edelstein",
                  "es": "Gema plateada", "pt-br": "Gema transparente", "zh-cn": "透明宝石"},
    "gem_clear_2": {"en": "Second Clear Gem", "ru": "Второй прозрачный самоцвет", "uk": "Другий прозорий самоцвіт",
                    "de": "Zweiter klarer Edelstein", "es": "Segunda gema plateada", "pt-br": "Segunda gema transparente",
                    "zh-cn": "第二颗透明宝石"},
    "gem_blue": {"en": "Blue Gem", "ru": "Синий самоцвет", "uk": "Синій самоцвіт", "de": "Blauer Edelstein",
                 "es": "Gema azul", "pt-br": "Gema azul", "zh-cn": "蓝宝石"},
    "gem_green": {"en": "Green Gem", "ru": "Зелёный самоцвет", "uk": "Зелений самоцвіт", "de": "Grüner Edelstein",
                  "es": "Gema verde", "pt-br": "Gema verde", "zh-cn": "绿宝石"},
    "gem_purple": {"en": "Purple Gem", "ru": "Фиолетовый самоцвет", "uk": "Фіолетовий самоцвіт", "de": "Lila Edelstein",
                   "es": "Gema morada", "pt-br": "Gema roxa", "zh-cn": "紫宝石"},
    "gem_red": {"en": "Red Gem", "ru": "Красный самоцвет", "uk": "Червоний самоцвіт", "de": "Roter Edelstein",
                "es": "Gema roja", "pt-br": "Gema vermelha", "zh-cn": "红宝石"},
    "gem_yellow": {"en": "Yellow Gem", "ru": "Жёлтый самоцвет", "uk": "Жовтий самоцвіт", "de": "Gelber Edelstein",
                   "es": "Gema amarilla", "pt-br": "Gema amarela", "zh-cn": "黄宝石"},
    "gem_orange": {"en": "Orange Gem", "ru": "Оранжевый самоцвет", "uk": "Помаранчевий самоцвіт",
                   "de": "Oranger Edelstein", "es": "Gema naranja", "pt-br": "Gema laranja", "zh-cn": "橙宝石"},
    "relic": {"en": "Relic", "ru": "Реликвия", "uk": "Реліквія", "de": "Relikt", "es": "Reliquia", "pt-br": "Relíquia",
              "zh-cn": "遗物"},
    "relic_sapphire": {"en": "Sapphire Relic", "ru": "Сапфировая реликвия", "uk": "Сапфірова реліквія",
                       "de": "Saphirrelikt", "es": "Reliquia de zafiro", "pt-br": "Relíquia de safira", "zh-cn": "蓝宝石遗物"},
    "relics_sapphire": {"en": "Sapphire Relics", "ru": "Сапфировые реликвии", "uk": "Сапфірові реліквії",
                        "de": "Saphirrelikte", "es": "Reliquias de zafiro", "pt-br": "Relíquias de safira",
                        "zh-cn": "蓝宝石遗物"},
    "relics_gold": {"en": "Gold Relics", "ru": "Золотые реликвии", "uk": "Золоті реліквії", "de": "Goldrelikte",
                    "es": "Reliquias de oro", "pt-br": "Relíquias de ouro", "zh-cn": "黄金遗物"},
    "relics_platinum": {"en": "Platinum Relics", "ru": "Платиновые реликвии", "uk": "Платинові реліквії",
                        "de": "Platinrelikte", "es": "Reliquias de platino", "pt-br": "Relíquias de platina",
                        "zh-cn": "白金遗物"},
    "relic_gold": {"en": "Gold Relic", "ru": "Золотая реликвия", "uk": "Золота реліквія", "de": "Goldrelikt",
                   "es": "Reliquia de oro", "pt-br": "Relíquia de ouro", "zh-cn": "黄金遗物"},
    "relic_platinum": {"en": "Platinum Relic", "ru": "Платиновая реликвия", "uk": "Платинова реліквія",
                       "de": "Platinrelikt", "es": "Reliquia de platino", "pt-br": "Relíquia de platina", "zh-cn": "白金遗物"},
}


def spelled(texts):
    """One text in the three languages; the second game writes the names of its levels in capitals."""
    texts = {language: SMALL.sub(lambda found: found[0].lower(), text.title()) if text.isupper() else text
             for language, text in texts.items()}
    return {language: text for language, text in texts.items() if language == "en" or text != texts["en"]}


def texts(pack):
    """code of a level -> field -> language -> text."""
    out = {}
    for language in LANGUAGES:
        for name in pack.find(rf"_zoneinfo_{language}\.lng$"):
            if found := CODE.search(name):
                for owner, field, text in Objects(pack.read(name)).texts():
                    if text and text.strip() and field and field.startswith("CZoneInfo::_"):
                        out.setdefault(found[1].lower(), {}).setdefault(field[12:], {})[language] = text.strip()
    return out


def gems(folder, part):
    """code of a level -> the gems its spot on the map names; the later games name only what lies there besides the box gem."""
    file, spot, field = SPOTS[part]
    out = {}
    pack = Archive(folder / f"archives/L{part}00_Hub.pak")
    for name in pack.find(file):
        objects = Objects(pack.read(name))
        for label, at in objects.named.items():
            if not (found := re.search(spot, label, re.I)):
                continue
            code = found[1] if found.groups() else (objects.other(at + 64) or ("", ""))[1][:4]
            here = [gem for bit, gem in GEMS.items() if objects.number(at + field) >> bit & 1]
            if re.fullmatch(r"l\d\d\d", code.lower()):
                out.setdefault(code.lower(), set()).update(here)
    return {code: sorted(here, key=list(GEMS.values()).index) for code, here in out.items()}, pack


def build(folder) -> dict:
    folder = Path(folder)
    zones = Archive(folder / "archives/chunkInfos.pak")
    words = texts(zones)
    platform = Archive(folder / "archives/permanent_pc.pak")
    titles = {}
    for language in LANGUAGES:
        for _, field, text in Objects(platform.read(platform.find(rf"/pcplatformstrings_{language}\.lng$")[0])).texts():
            if found := re.search(r"_crash([123])DisplayName$", field or ""):
                titles.setdefault(found[1], {})[language] = text
    times, crystals = {}, set()
    for name in zones.find(r"_zoneinfo\.igz$"):
        if found := CODE.search(name):
            objects = Objects(zones.read(name))
            if objects.of("CStatisticData"):                                   # only a level with a time trial has one
                zone = objects.of("CZoneInfo")[0]
                times[code := found[1].lower()] = [round(objects.real(zone + at) * 100) for at in (72, 68, 64)]
                if code[1] != "1" and not objects.number(zone + 160) & SECRET:
                    crystals.add(code)
    lists, keys = hashlib.sha256(), set()
    for path in sorted((folder / "archives").glob("L1*.pak")):
        pack = Archive(path)
        lists.update("\n".join(pack.names).encode())
        if pack.find(KEY):
            keys.add(path.name[:4].lower())

    table, files = {"parts": {part: spelled(names) for part, names in sorted(titles.items())}, "levels": {}}, {}
    for part, expected in EXPECTED.items():
        lying, hub = gems(folder, part)
        files[f"archives/L{part}00_Hub.pak"] = hub.sha256()
        counted = dict.fromkeys(expected, 0)
        for code in sorted(code for code in words if code[1] == part):
            level = {"name": spelled(words[code].get("bossName") or words[code].get("displayName") or {})}
            if not level["name"]:
                continue
            if code in times:
                here = ["gem_clear"] * (part != "1") + lying.get(code, [])
                level["holds"] = ["crystal"] * (code in crystals) + here + ["key"] * (code in keys)
                level["relics"] = times[code]
                hint = words[code].get("hint", {})
                for pattern, goal in HINTS:
                    if found := re.search(pattern, hint.get("en", "")):
                        level["hint"], level["goal"] = spelled(hint), goal(found, here)
                        break
            table["levels"][code] = level
            holds = level.get("holds", [])
            counted["levels"] += code in times
            counted["crystals"] += "crystal" in holds
            counted["gems"] += sum(thing.startswith("gem_") for thing in holds)
            counted["colored"] += sum(thing in COLORED for thing in holds)
            counted["keys"] += "key" in holds
            counted["bosses"] += code[0] == "b"
        counted["gems"] += bool(hub.find(r"_hub_collectible_gem_clear_spawner\.igz$"))   # the reward for the relics
        assert counted == expected, (part, counted)
    files = {"archives/chunkInfos.pak": zones.sha256(), "archives/permanent_pc.pak": platform.sha256(), **files}
    return {"_source": {"game": "Crash Bandicoot N. Sane Trilogy", "appid": 731490, "files": files,
                        "sha256_of_the_file_lists_of_the_levels_of_part_1": lists.hexdigest()},
            **table, "totals": EXPECTED, "words": WORDS}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    table = build(sys.argv[1])
    OUT.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{OUT}: {len(table['levels'])} levels and bosses, {sum('hint' in row for row in table['levels'].values())} hints")


if __name__ == "__main__":
    main()
