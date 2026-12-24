"""What the card of Hollow Knight counts and says, read from the installed game and from Steam without running anything.

    python games/hollow_knight/tables.py "<Steam library>/steamapps/common/Hollow Knight" --steam "<folder of Steam>"

writes plugin/py_modules/ddsaves/data/hollow_knight.json from three places:
  Assembly-CSharp.dll      what PlayerData.CountGameCompletion adds up to 112 %, the caps and the order of the zones,
                           through `ilspycmd`.
  UserGameStatsSchema_367520.bin  the achievements as Steam lists them: the open texts our words are compared with, and the
                           name of the Steel Soul mode.
  the present table        names of the zones and of the nails in English and Russian. The game keeps its texts packed with the
                           key it uses for saves, so they are not read again and no language is added: other languages show
                           the English names.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
STEAM = {"en": "english", "ru": "russian", "de": "german", "es": "spanish", "pt-br": "brazilian", "zh-cn": "schinese"}
# our words; the second one names the achievement whose text has the same noun in every language of the game
WORDS = {
    "hallownest": ("HUNTER_1", ("Hallownest", "Халлоунест", "Халлоунест", "Heilandsnest", "Hallownest", "Hallownest", "圣巢")),
    "charms": ("BLESSED", ("Charms", "Амулеты", "Амулети", "Talismane", "Amuletos", "Amuletos", "护符")),
    "grubs": ("METAMORPHOSIS", ("Grubs", "Гусенички", "Гусенята", "Larven", "Larvas", "Larvas", "幼虫")),
    "journal": ("HUNTER_1", ("Hunter's Journal", "Журнал охотника", "Журнал мисливця", "Journal des Jägers", "Diario del Cazador",
                             "Diário do Caçador", "猎人日志")),
    "trials": ("ZOTE", ("Colosseum of Fools", "Колизей глупцов", "Колізей дурнів", "Kolosseum der Narren",
                        "Coliseo de los Insensatos", "Coliseu dos Tolos", "愚人斗兽场")),
    "pantheons": ("PANTHEON1", ("Pantheons", "Пантеоны", "Пантеони", "Pantheons", "Panteones", "Panteões", "万神殿")),
    "essence": ("ASCENSION", ("Essence", "Сущность", "Сутність", "Essenz", "Esencia", "Essência", "精华")),
    "soul_vessels": ("WORLDSOUL", ("Soul Vessels", "Сосуды души", "Посудини душі", "Seelengefäße", "Vasijas de alma",
                                   "Receptáculos de alma", "灵魂容器")),
    "dreamers": (None, ("Dreamers", "Грезящие", "Мрійники", "Träumer", "Soñadores", "Sonhadores", "守梦者")),
    "warrior_dreams": (None, ("Warrior dreams", "Грезы воинов", "Мрії воїнів", "Kriegerträume", "Sueños de guerreros",
                              "Sonhos de guerreiros", "战士之梦")),
    "bosses": (None, ("Bosses", "Боссы", "Боси", "Bosse", "Jefes", "Chefes", "首领")),
    "powers": (None, ("Powers", "Силы", "Сили", "Kräfte", "Poderes", "Poderes", "力量")),
    "abilities": (None, ("Abilities", "Способности", "Здібності", "Fähigkeiten", "Habilidades", "Habilidades", "能力")),
    "spells": (None, ("Spells", "Заклинания", "Заклинання", "Zauber", "Hechizos", "Feitiços", "法术")),
    "nail_arts": (None, ("Nail arts", "Искусства гвоздя", "Мистецтва цвяха", "Nagelkünste", "Artes del aguijón",
                         "Artes do ferrão", "骨钉技艺")),
    "shade": ("PANTHEON4", ("Your Shade waits: {zone}, {geo} Geo", "Тень ждёт вас: {zone}, {geo} гео",
                            "Тінь чекає на вас: {zone}, {geo} гео", "Dein Schatten wartet: {zone}, {geo} Geo",
                            "Tu Sombra te espera: {zone}, {geo} geo", "Sua Sombra espera por você: {zone}, {geo} geo",
                            "你的阴影在等你：{zone}，{geo} 吉欧")),
    "shade_without_geo": ("PANTHEON4", ("Your Shade waits: {zone}", "Тень ждёт вас: {zone}", "Тінь чекає на вас: {zone}",
                                        "Dein Schatten wartet: {zone}", "Tu Sombra te espera: {zone}",
                                        "Sua Sombra espera por você: {zone}", "你的阴影在等你：{zone}")),
    "fallen": ("STEELSOUL", ("Steel Soul: the journey is over", "Стальная душа: путь окончен", "Сталева душа: шлях завершено",
                             "Seele aus Stahl: Die Reise ist vorbei", "Alma de Acero: el viaje ha terminado",
                             "Alma de Aço: a jornada acabou", "钢铁之魂：旅程已结束")),
}
STEEL_SOUL_UK = "Сталева душа"   # the game has no Ukrainian


def binary_vdf(raw: bytes, at: int = 0):
    """Steam's binary KeyValues: a tree with texts and numbers."""
    tree = {}
    while True:
        kind, at = raw[at], at + 1
        if kind == 8:
            return tree, at
        end = raw.index(b"\0", at)
        key, at = raw[at:end].decode("utf-8", "replace"), end + 1
        if kind == 0:
            tree[key], at = binary_vdf(raw, at)
        elif kind == 1:
            end = raw.index(b"\0", at)
            tree[key], at = raw[at:end].decode("utf-8", "replace"), end + 1
        elif kind in (2, 3, 7):
            size = 8 if kind == 7 else 4
            tree[key], at = int.from_bytes(raw[at:at + size], "little"), at + size
        else:
            raise ValueError(f"a value of kind {kind}")


def achievements(raw: bytes) -> dict:
    """{name in the code: {language: (title, description)}}"""
    stats = next(iter(binary_vdf(raw)[0].values()))["stats"].values()
    return {bit["name"]: {code: (bit["display"]["name"].get(name, "").strip(), bit["display"]["desc"].get(name, "").strip())
                          for code, name in STEAM.items()}
            for stat in stats for bit in (stat.get("bits") or {}).values()}


def completion(code: str) -> dict:
    """CountGameCompletion as the card shows it. Every percent of the 112 must be found, or the game has changed."""
    method = code[code.index("void CountGameCompletion()"):code.index("void CountCharms()")]
    adds = [(re.split(r" \|\| ", flags), int(value)) for flags, value in
            re.findall(r"if \(([^)]+)\)\s*{\s*completionPercentage \+= (\d)f;", method)]
    levels = re.findall(r"completionPercentage \+= (\w+Level);", method)
    first_trial = next(at for at, (flags, _) in enumerate(adds) if flags[0].startswith("colosseum"))
    kinds = {"dreamers": r"(lurien|hegemol|monomon)Defeated", "warrior_dreams": r"killedGhost\w+",
             "trials": r"colosseum\w+Completed", "nail_arts": r"has(Cyclone|DashSlash|UpwardSlash)"}
    flags = {"dreamers": [], "bosses": [names[0] for names, _ in adds[:first_trial]], "warrior_dreams": [], "trials": [],
             "abilities": [names[0] for names, value in adds if value == 2], "nail_arts": []}
    for kind, pattern in kinds.items():
        flags[kind] = [names[0] for names, _ in adds if re.fullmatch(pattern, names[0])]
    flags["pantheons"] = sorted(set(re.findall(r"public BossSequenceDoor\.Completion (bossDoorStateTier\d);", code)))
    charms = code[code.index("void CountCharms()"):].split("public void", 1)[0].count("charmsOwned++")
    full = {name: int(value) for name, value in re.findall(
        r"(\w+Level|nailSmithUpgrades) = (\d+);", code[code.index("void AddGGPlayerDataOverrides()"):])}
    caps = {name: int(value) for name, value in re.findall(r"\b(maxHealthCap|MPReserveCap) = (\d+);", code)}
    start = int(re.search(r"completionPercentage \+= maxHealthBase - (\d);", method)[1])
    total = {"spells": sum(full[name] for name in levels), "nail": full["nailSmithUpgrades"], "charms": charms,
             "masks": caps["maxHealthCap"], "soul_vessels": caps["MPReserveCap"] // 33}
    percent = (sum(value for _, value in adds) + charms + total["spells"] + total["nail"]
               + total["masks"] - start + total["soul_vessels"])
    if percent != 112:
        raise ValueError(f"the game counts to 112 %, the script to {percent} %")
    return {"flags": flags, "spells": levels, "total": total}


def words(achieved: dict) -> dict:
    result = {}
    for word, (name, texts) in WORDS.items():
        result[word] = dict(zip(LANGUAGES, texts))
        for code in STEAM if name else ():
            official = " ".join(achieved[name][code]).casefold()
            text = result[word][code].split("{")[0].casefold()
            parts = ([text[at:at + 2] for at in range(len(text) - 1)] if code == "zh-cn" else
                     [part[:5] for part in re.findall(r"\w{4,}", text)])
            if not any(part in official for part in parts):
                raise ValueError(f"{word} in {code} is not the word of the game: {official}")
    result["steel_soul"] = {code: achieved["STEELSOUL"][code][0] for code in STEAM} | {"uk": STEEL_SOUL_UK}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path)
    parser.add_argument("--steam", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/hollow_knight.json")
    args = parser.parse_args()
    library = args.game / "hollow_knight_Data/Managed/Assembly-CSharp.dll"
    schema = args.steam / "appcache/stats/UserGameStatsSchema_367520.bin"

    def code(name):
        result = subprocess.run(["ilspycmd", "-t", name, str(library)], capture_output=True, text=True, encoding="utf-8")
        if result.returncode or "enum " not in result.stdout and "class " not in result.stdout:
            raise RuntimeError(f"ilspycmd could not show {name}: {result.stderr[:200]}")
        return result.stdout

    present = json.loads(args.output.read_text(encoding="utf-8"))
    order = re.findall(r"^\s*([A-Z_]+),?\s*$", code("GlobalEnums.MapZone"), re.M)
    names = {order[int(key)] if key.isdigit() else key: value for key, value in present["zones"].items()}
    achieved = achievements(schema.read_bytes())
    table = completion(code("PlayerData"))
    table["total"]["grubs"] = max(map(int, re.findall(r"grubsCollected >= (\d+)", code("GameManager"))))
    table["total"]["essence"] = int(re.search(r"\d+", achieved["ASCENSION"]["en"][1])[0])
    table = {
        "zone_order": order,
        "zones": {zone: {code: names[zone][code] for code in ("en", "ru")} for zone in order if zone not in ("NONE", "TEST_AREA")},
        "nails": [{code: nail[code] for code in ("en", "ru")} for nail in present["nails"]],
        **table,
        "word": words(achieved),
        "_source": {"files": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (library, schema)},
                    "zones and nails": "names of the table shipped since version 0.1.0",
                    "fallbacks": {code: "en" for code in LANGUAGES if code not in ("en", "ru")}},
    }
    args.output.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print({key: len(value) for key, value in table.items()}, table["total"], {kind: len(v) for kind, v in table["flags"].items()})


if __name__ == "__main__":
    main()
