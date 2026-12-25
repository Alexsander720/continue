"""Builds plugin/py_modules/ddsaves/data/ghost_of_tsushima.json from an installed Ghost of Tsushima DIRECTOR'S CUT.

    pip install lz4
    python games/ghost_of_tsushima/tables.py "<library>/steamapps/common/Ghost of Tsushima DIRECTOR'S CUT"

tools/sucker_punch.py reads the files of the game; none of them is encrypted. What is taken:
  counters    what the card counts: a list of steps of the story tree. A save keeps the state of every step.
              The lists are the game's own: the condition of an achievement, or the steps that add to one of its numbers.
              A tale that may end in two ways is a list of its own: either end counts
  journey     the tales of Jin's Journey: a tale is over when it has finished steps and none that is running
  tales       tale -> [title, {step: its objective in `lines`}]
  acts        the screens that announce an act of the story
  legends, stances, katana    the titles of the legend, the four stances, the upgrades of the katana, the last one of them
              for New Game+
  places      the zones of the two islands seen from above, in metres, the smallest first: [number of the name, ring…]
  counties    [name, region, ring…]
"""
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from sucker_punch import Game, Story, World, inside, name_hash, plain, texts  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/ghost_of_tsushima.json"
LANGUAGES = {"en": "english", "ru": "russian", "de": "german", "es": "spanish", "pt-br": "brazilian", "zh-cn": "chinese_s"}
# A text has a number instead of a name.
WORDS = {
    "story": 0x37065A2C2A29564D, "activities": 0xC9BB06B55A0D9A1D, "collections": 0xCB06802232AB2FD8,
    "iki": 0x799C05C3679D1088, "legend": 0x311F4A0D3BAC5BD7, "stances": 0x3CD453452A0AF8FC, "katana": 0x2A99113E07C60987,
    "supplies": 0x1E66C143BC07C070, "flowers": 0x68262677D4AA9A0F, "prologue": 0xFE433E82853EC571,
}
POINTS = 0xC69A2394B754067D        # "Earn Technique Points by…": only the highlighted words
JOURNEY = 0x352BEF98B21DDF2F
# counter -> (its name, how many there are, where its list is)
COUNTERS = {
    "tales": (0x3CE11C78BA93203A, 61, "t_trophy_gp_silver_path_completionist"),
    "mythic": (0x207418C82F3BF876, 7, 0x50629316A01AA107),
    "inari": (0x76694978B56ADFE7, 49, 0xA5BCFDD2F51E666B),
    "springs": (0x3E428C047A10F74D, 18, "t_trophy_sp_minigame_onsen"),
    "haiku": (0x8CA7B2BC2EDE4B40, 19, ("t_trophy_sp_minigame_completionist", "haiku|death_poem")),
    "bamboo": (0x33298DF131C680BA, 16, ("t_trophy_sp_minigame_completionist", "^m_bb_")),
    "shinto": (0x8183107CD530B22D, 16, 0x4B05EA84DDB9B846),
    "lighthouses": (0xD683E8DE347A3ABA, 8, 0xA57B29A902BDD993),
    "pillars": (0xF54870E2EE820E12, 23, (0x1FB59E6BB9ADF70C, "^m_ec_")),
    "duels": (0x9A0E85819042B530, 25, 0x3587062EA9E28C95),
    "occupied": (0xB04CB2C86F15E67D, 56, None),
    "banners": (0x6826228044D38C8E, 80, "m_co_sashimono_banners/tg_col_banners"),
    "artifacts": (0x915BDC03A9980C3A, 50, "m_co_artifacts/tg_col_artifacts"),
    "records": (0x71DBD312BF29ABC6, 40, "m_co_journals/tg_col_journals"),
    "crickets": (0x170C0E7AE00F0A69, 20, "m_co_crickets/tg_col_crickets"),
    "iki_tales": (0x3CE11C78BA9166B3, 8, "t_trophy_bp_sakai_of_relief"),
    "iki_occupied": (0xB04CB2C86F15E67D, 6, "t_trophy_bp_won_and_done"),
    "iki_memories": (0xACD91944293DCF8F, 5, "t_trophy_bp_like_yesterday"),
    "iki_sanctuaries": (0x7085BB6F5B2BBD23, 9, "t_trophy_bp_islands_messengers"),
    "iki_archery": (0x3B09DC7AD438FB87, 8, "t_trophy_bp_deadeye"),
    "iki_records": (0x8B292FFB6812767A, 25, "m_co_iki_journals/tg_col_iki_journals"),
    "iki_banners": (0x6A5242278072FB22, 30, "m_co_iki_banners/tg_col_iki_banners"),
}
# The places the Mongols hold are the only list without a condition of its own; the save marks a freed one.
UKRAINIAN = {       # The game has no Ukrainian: plain words are translated here, names of places and tales stay English.
    "story": "Сюжет", "activities": "Заняття", "collections": "Колекції", "iki": "Острів Ікі", "legend": "Легенда",
    "stances": "Стійки", "katana": "Катана Сакаї", "supplies": "Припаси", "flowers": "Квіти", "prologue": "Пролог",
    "technique_points": "Очки технік", "journey": "Подорож Дзіна", "tales": "Історії Цусіми", "mythic": "Міфічні історії",
    "inari": "Святилища Інарі", "springs": "Гарячі джерела", "haiku": "Хайку", "bamboo": "Рубка бамбука",
    "shinto": "Святилища сінто", "lighthouses": "Маяки", "pillars": "Стовпи честі", "duels": "Поєдинки",
    "occupied": "Захоплені місця", "banners": "Знамена сашімоно", "artifacts": "Монгольські артефакти", "records": "Записи",
    "crickets": "Співочі цвіркуни", "iki_tales": "Історії Ікі", "iki_occupied": "Захоплені місця",
    "iki_memories": "Спогади про батька", "iki_sanctuaries": "Притулки тварин", "iki_archery": "Випробування лучників",
    "iki_records": "Записи Ікі", "iki_banners": "Знамена клану Сакаї", "stone": "Стійка Каменя", "water": "Стійка Води",
    "wind": "Стійка Вітру", "moon": "Стійка Місяця",
}
OCCUPIED = re.compile(r"herodest_discovery_(?:roadblock_(?:izu|toy|kam)_\w+|farmstead_\w+|warcamp_\w+|town_izu_(?:azamo|komatsu)"
                      r"|town_kam_izumi|poi_izu_castle_kanada|poi_toy_castle_shimura)")
MAIN, IKI_MAIN = (0, 2, 3, 5, 7), (13,)
TALES = (*MAIN, 1, *IKI_MAIN, 8, 9, 10, 11, 12, 14, 15, 16, 19, 20, 21, 22, 29, 30, 33)
AGAIN = re.compile(r"_replay$|_ngp_")
STANCES = ("stone", "water", "wind", "moon")
REGIONS = {"izu": "izuhara", "toy": "toyotama", "kam": "kamiagata", "iki": "iki"}
# The number of a name joined to one of these gives the number of the text.
OF_RANK, OF_STANCE, OF_COUNTY = 0x7126BD5F5EEC66C7, 0x7FCA7AB205377518, 0x01AB4A264EEF8B30
OF_REGION, OF_PLACE, OF_ACT = 0x0B6B258727A5CF82, 0x53BF03BEFF32571C, 28
NOT_A_PLACE = re.compile(r"Merchant|Trapper|Bowyer|Armorer|Swordsmith|Storyteller|Voiceless|^Duel|^Memory of|^Tale$")
NEAR = 10000        # a zone may lie this far from the point its name is written at: 100 metres


class Words:
    def __init__(self, game):
        self.files, self._said = {}, {}
        for code, name in LANGUAGES.items():
            package = game.read(f"lang_{name}_text.xpps")
            self.files[f"lang_{name}_text.xpps"] = package.sha256()
            self._said[code] = texts(package)

    def __contains__(self, key):
        return bool(plain(self._said["en"].get(key) or ""))

    def __getitem__(self, key):
        return {code: plain(said.get(key) or "") or plain(self._said["en"][key]) for code, said in self._said.items()}

    def own(self, name, key):
        """The words for a line of the card."""
        said = self[key]
        if key == POINTS:
            said = {code: re.search("\uf004(.+?)\uf005", text[key])[1] for code, text in self._said.items()}
            said = {code: text[0].upper() + text[1:] for code, text in said.items()}
        return {**said, "uk": UKRAINIAN[name]}

    def first(self, keys):
        return next((key for key in keys if key in self), None)


def joined(path):
    return "/".join(path)


def counters(story, words):
    adding = story.adding()
    conditions = {step.path[-1]: story.condition(step) for step in story.steps if (step.path[-1] or "").startswith("t_trophy")}

    def enough(tree):
        """The steps that settle one point of an achievement: any of them does, a tale may end in two ways."""
        if tree[0] == "any":
            return [name for branch in tree[1] for name in enough(branch)]
        assert tree[0] == "step" and tree[2] == 2, tree
        whole = [story.steps[index] for mission in story.missions if mission.path == tree[1] for index in mission.steps]
        assert len(whole) < 2, tree
        return [joined(step.path) for step in whole or [story.by_path[tree[1]]]]

    def steps(source):
        if source is None:
            return [[joined(step.path)] for step in story.steps if OCCUPIED.fullmatch(step.path[-1] or "")]
        if isinstance(source, tuple):
            return [row for row in steps(source[0]) if re.search(source[1], row[0])]
        if isinstance(source, int):
            return [[joined(step.path)] for step in adding[source]]
        if "/" in source:
            return [[joined(step.path)] for step in story.steps if joined(step.path[:-1]) == source]
        (total, (kind, branches)), = conditions[source]
        assert kind == "all" and total == len(branches), source
        return [enough(branch) for branch in branches if branch[0] in ("step", "any")]     # the rest compare a number

    found = {}
    for key, (name, total, source) in COUNTERS.items():
        rows = steps(source)
        assert len(rows) == total, (key, len(rows))
        found[key] = {"name": words.own(key, name), "steps": [row[0] if len(row) == 1 else row for row in rows]}
    found["occupied"]["mark"] = 0x20
    return found


def one_line(text):
    """An objective of one sentence needs no full stop: some languages of the game have it, some do not."""
    return text[:-1] if re.fullmatch(r"[^.!?。！？]+[.。]", text) else text


def tales(story, words, known):
    """The tales with a title, and what each of them asks for."""
    found = {}
    for mission in story.missions:
        name = mission.path[-1]
        if mission.kind not in TALES or mission.title not in words or words[mission.title]["en"] == "Tale":
            continue
        assert name not in found, name
        steps = {}
        for index in mission.steps:
            key = words.first(story.objective(index))
            if key:
                text = {code: one_line(said) for code, said in words[key].items()}
                steps[story.steps[index].path[-1]] = known.setdefault(json.dumps(text, ensure_ascii=False), len(known))
        found[name] = [words[mission.title], steps]
    return found


def journey(story, words, kinds, aside=()):
    """The tales of the main story but those that count among the side tales."""
    return [name for mission in story.missions for name in [joined(mission.path)] if mission.kind in kinds
            and mission.title in words and not AGAIN.search(name) and not any(step.startswith(name + "/") for step in aside)]


def acts(story, words):
    """The loading screen of an act: the step that shows it holds its title."""
    found = []
    for step in story.steps:
        if re.fullmatch(r"t_game_story_load_screen_\d+", step.path[-1] or ""):
            title = next(story.package.u64(at + 8) for at in step.parts if story.package.u32(at) == OF_ACT)
            found.append([joined(step.path), words[title]])
    return sorted(found)


# ---------------------------------------------------------------- the map

def area(rings):
    return sum(abs(sum(ax * by - bx * ay for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]))) / 2 for ring in rings)


def away(rings, x, y):
    """How far a point lies from an outline."""
    if inside(rings, x, y):
        return 0
    best = math.inf
    for ring in rings:
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            dx, dy = bx - ax, by - ay
            along = ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)
            along = max(0, min(1, along))
            best = min(best, math.hypot(ax + along * dx - x, ay + along * dy - y))
    return best


def metres(rings):
    """Rounded, without corners that fall into one."""
    out = []
    for ring in rings:
        points = [[round(x / 100), round(y / 100)] for x, y in ring]
        points = [point for number, point in enumerate(points) if point != points[number - 1]]
        if len(points) > 2:
            out.append([value for point in points for value in point])
    return out


def titled(world, story, words, kind):
    """{number: (the text with the name of the place, its discovery)} of the objects that have a name."""
    found = {}
    for number, item in sorted(kind.items()):
        key = discovery = None
        for what, value in world.parts(item):
            if what == "text" and key is None and value in words:
                key = value
            elif what == "names" and discovery is None:
                discovery = next((name for name in map(story.names.get, value) if (name or "").startswith("herodest_discovery_")), None)
        if key is None and discovery:
            key = name_hash(discovery, OF_PLACE)
        if key in words:
            found[number] = key, discovery or ""
    return found


def zones(world, story, words):
    """The volumes an object stands among belong to it or to the next one with a name: to the nearer of the two."""
    found = {"tsu": [], "iki": []}
    for kind in world.kinds:
        names = titled(world, story, words, kind)
        if len(names) < 8:
            continue
        own, order, side = {}, [], 0
        for number, item in sorted(kind.items()):
            outline = world.outline(item)
            if outline and outline.rings:
                order.append((number, item, outline.rings))
        numbers = sorted(names)
        for number, item, rings in order:
            points = [point for ring in rings for point in ring]
            x, y = (sum(point[axis] for point in points) / len(points) for axis in (0, 1))
            while side < len(numbers) and numbers[side] < number:
                side += 1
            near = min(numbers[max(0, side - 1):side + 1] + ([number] if number in names else []),
                       key=lambda other: math.dist(kind[other].at[:2], (x, y)))
            if away(rings, *kind[near].at[:2]) <= NEAR and area(rings) > area(own.get(near, ())):
                own[near] = rings
        island = "iki" if any("_iki_" in discovery + "_" for _, discovery in names.values()) else "tsu"
        found[island] += [(area(rings), words[names[number][0]], metres(rings)) for number, rings in own.items()]
    return found


def places(world, story, words, known):
    found = {}
    for island, rows in zones(world, story, words).items():
        rows = sorted((row for row in rows if row[2] and not NOT_A_PLACE.search(row[1]["en"])), key=lambda row: row[0])
        found[island] = [[known.setdefault(json.dumps(name, ensure_ascii=False), len(known)), *rings] for _, name, rings in rows]
    return found


def counties(world, story, words):
    found = {"tsu": [], "iki": []}
    for number, outline in world.prefectures():
        region, county = story.names[number].removeprefix("herodest_discovery_prefecture_").split("_")
        found["iki" if region == "iki" else "tsu"].append(
            [words[name_hash(county, OF_COUNTY)], words[name_hash(REGIONS[region], OF_REGION)], *metres(outline.rings)])
    assert len(found["tsu"]) == 16 and len(found["iki"]) == 2, found
    return found


def build(folder) -> dict:
    game = Game(folder)
    words, sprig, tsu = Words(game), game.read("game.sprig.xpps"), game.read("tsu.xpps")
    story, world = Story(sprig), World(tsu)
    lines, names = {}, {}
    counted = counters(story, words)
    table = {
        "word": {key: words.own(key, number) for key, number in {**WORDS, "technique_points": POINTS}.items()},
        "counters": counted,
        "journey": {"name": words.own("journey", JOURNEY), "tsu": journey(story, words, MAIN),
                    "iki": journey(story, words, IKI_MAIN, counted["iki_tales"]["steps"])},
        "legends": {"names": [words[name_hash(str(number), OF_RANK)] for number in range(11)],
                    "steps": [f"tgrp_restore_tsushima_rewards/rwdtask_L{number}_TITLE" for number in range(1, 11)]},
        "stances": {name: [f"huptask_{name}_stance", words.own(name, name_hash(name, OF_STANCE))] for name in STANCES},
        "katana": [f"tgrp_sword_katana_upgrades/guptask_sword_upgrade_{number}" for number in range(1, 8)],
        "acts": acts(story, words),
        "tales": tales(story, words, lines),
        "places": places(world, story, words, names),
        "counties": counties(world, story, words),
    }
    known = {joined(step.path) for step in story.steps}
    others = (*table["legends"]["steps"], *table["katana"], *(step for step, _ in table["stances"].values()))
    missing = [path for path in others if path not in known]
    assert not missing and len(table["journey"]["tsu"]) == 24 and len(table["journey"]["iki"]) == 9, (missing, table["journey"])
    files = {**words.files, "game.sprig.xpps": sprig.sha256(), "tsu.xpps": tsu.sha256()}
    return {"_source": {"game": "Ghost of Tsushima DIRECTOR'S CUT", "appid": 2215430, "files": dict(sorted(files.items())),
                        "fallbacks": {"uk": "en"}},
            **table, "lines": [json.loads(line) for line in lines], "names": [json.loads(name) for name in names]}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    table = build(sys.argv[1])
    OUT.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{OUT}: {len(table['counters'])} counters, {len(table['tales'])} tales, {len(table['lines'])} objectives, "
          f"{len(table['places']['tsu'])} and {len(table['places']['iki'])} places, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
