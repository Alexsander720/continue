"""Builds plugin/py_modules/ddsaves/data/cyberpunk2077.json from an installed Cyberpunk 2077 with Phantom Liberty.

    pip install pyooz
    python games/cyberpunk2077/tables.py "<library>/steamapps/common/Cyberpunk 2077"

tools/red_engine.py reads the files of the game; none of them is encrypted. What is taken:
  places      every district and every named place inside one, by the number of its text: the save keeps that number
  jobs        the titles of the jobs, by the same number
  journal     job -> objective -> its line in `lines`; the save keeps the path of the objective that is tracked
  activities  gigs, NCPD scanner hustles and cyberpsychos: [what it is, the district whose achievement counts it]
  kinds, districts, attributes, life_paths, word    the words of the game for all of this

Nothing lists what counts towards "Complete all gigs and NCPD Scanner Hustles in Watson". The quest graphs do the counting:
the graph of an activity, or the graph that starts the small activities of a part of the city, adds one to the counter of
a district. The script follows them and stops when a district has another number of activities than its achievement.
"""
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from red_engine import Game, Settings  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/cyberpunk2077.json"
JOURNALS = ("base/journal/cooked_journal.journal", "ep1/journal/cooked_journal.journal")
QUESTS = ("base/quest/cyberpunk2077.quest", "ep1/quest/ep1.quest")
ACTIVITY = re.compile(r"(?:ma|sts)_(?:[a-z]{3}_[a-z]{3}(?:_se\d)?_\d+|ep1_\d+)")
COUNTERS = {"wat_achievement": "watson", "wbr_achievement": "westbrook", "cct_achievement": "city_center",
            "hey_achievement": "heywood", "std_achievement": "santo_domingo", "pac_achievement": "pacifica",
            "bls_achievement": "badlands", "dogtown_gigs_achievement": "dogtown"}
PINS = {"GangWatchVariant": "assaults", "HiddenStashVariant": "crimes", "OutpostVariant": "organized"}
WORDS = {
    "word": {"street_cred": "Gameplay-RPG-Skills-StreetCredName", "main_job": "UI-MappinTypes-Quest",
             "life_path": "Story-base-gameplay-gui-fullscreen-main_menu-character_creation_step_1-choose_a_lifepath",
             "attributes": "UI-ResourceExports-Attributes", "completed": "UI-Quests-Labels-CompletedQuests"},
    "kinds": {"gigs": "UI-Quests-Labels-StreetStories", "assaults": "UI-MappinTypes-GangWatch",
              "crimes": "UI-MappinTypes-HiddenStash", "organized": "UI-MappinTypes-Outpost",
              "psychos": "UI-MappinTypes-HuntforPsycho"},
    # what the description of a save calls them -> the words
    "attributes": {"strength": "Gameplay-RPG-Stats-Attributes-BodyName", "reflexes": "Gameplay-RPG-Stats-Attributes-ReflexesName",
                   "technicalAbility": "Gameplay-RPG-Stats-Attributes-TechnicalAbilityName",
                   "intelligence": "Gameplay-RPG-Stats-Attributes-IntelligenceName",
                   "cool": "Gameplay-RPG-Stats-Attributes-CoolName"},
    "life_paths": {"Nomad": "Gameplay-LifePaths-Nomad", "StreetKid": "Gameplay-LifePaths-Streetkid",
                   "Corporate": "Gameplay-LifePaths-Corporate"},
}
DISTRICTS = 21039       # the heading of the districts has no key, only this number
EXPECTED = {"gigs": 81, "assaults": 114, "crimes": 26, "organized": 17, "psychos": 17}


def journal(game):
    """(path, what it is, the entry) of everything the journals hold."""
    for name in JOURNALS:
        item = game.object(name)
        waiting = [((), item[item[0]["entry"]])]
        while waiting:
            above, node = waiting.pop()
            for ref in node.get("entries", []):
                entry = item[ref]
                path = (*above, entry.get("id", ""))
                waiting.append((path, entry))
                yield path, item.kinds[ref.number], entry, item


def graphs(game):
    """All quest graphs the two campaigns lead to: the path of the file -> the graph."""
    found, waiting = {}, list(QUESTS)
    while waiting:
        name = waiting.pop()
        if name not in found:
            found[name] = graph = game.object(name)
            waiting += [other.replace("\\", "/").lower() for other in graph.imports
                        if other.endswith(".questphase")] if graph else []
    return {name: graph for name, graph in found.items() if graph}


def counting(graph, node="questFactsDBManagerNodeDefinition", fact="factName"):
    """The nodes that touch the counter of a district: (number of the node, the counter, what it does)."""
    if any(counter.encode() in graph.data for counter in COUNTERS):
        for number in graph.of(node):
            what = graph[graph[number]["type"]] if graph[number].get("type") else {}
            if what.get(fact) in COUNTERS:
                yield number, what[fact], what


def leading_to(graph, node):
    """The activities whose quests end in this node, however many nodes lie between."""
    owner, before = {}, collections.defaultdict(list)
    for number, kind in enumerate(graph.kinds):
        if kind.endswith("NodeDefinition"):
            owner.update({socket.number: number for socket in graph[number].get("sockets", [])})
    for number in graph.of("graphGraphConnectionDefinition"):
        ends = [graph[number].get(end) for end in ("source", "destination")]
        if all(ends):
            source, destination = (owner.get(end.number) for end in ends)
            before[destination].append(source)
    seen, waiting, found = {node}, [node], set()
    while waiting:
        for other in before[waiting.pop()]:
            if other is not None and other not in seen:
                seen.add(other)
                waiting.append(other)
                found.update(ACTIVITY.findall(Path((graph[other].get("phaseResource") or "").replace("\\", "/")).stem))
    return found


def counted(game):
    """{activity: district}. A graph that only repairs the counters of old saves is left out: it repeats the others."""
    found, totals, named = {}, {}, set()
    for path, graph in graphs(game).items():
        name = Path(path).stem
        named.update(ACTIVITY.findall(name))
        for _, counter, what in counting(graph, "questAchievementManagerNodeDefinition"):
            totals[counter] = what["maxValue"]
        if "bugfix" in name:
            continue
        for node, counter, _ in counting(graph):
            own = [] if name.endswith("_minor_activities") else ACTIVITY.findall(name)[:1]
            shared = leading_to(graph, node) if name.endswith("_minor_activities") else ()
            for activity in (*own, *shared):
                assert found.setdefault(activity, COUNTERS[counter]) == COUNTERS[counter], activity
    numbers = collections.Counter(found.values())
    assert len(totals) == len(COUNTERS) and all(numbers[COUNTERS[key]] == total for key, total in totals.items()), (totals, numbers)
    return found, named


def activities(game, entries):
    """{activity: [kind, district or None]}: what has a pin of its own on the map of the city."""
    district, named = counted(game)
    rows = {}
    for path, kind, entry, item in entries:
        name = path[-1]
        if kind == "gameJournalQuest" and entry.get("type") == "CyberPsycho":
            rows[name] = ["psychos", None]
        elif kind == "gameJournalQuest" and name.startswith("sts_") and entry.get("type") == "StreetStory" and name in named:
            rows[name] = ["gigs", district.get(name)]                # "Hothead" has a page in the journal and no quest
        elif kind == "gameJournalPointOfInterestMappin" and name.startswith("ma_") and name in district:
            rows[name] = [PINS[item[entry["mappinData"]["typedVariant"]]["variant"]], district[name]]
    assert not district.keys() - rows.keys(), district.keys() - rows.keys()
    return dict(sorted(rows.items()))


def lines(game, entries):
    """The texts of the objectives: many of them say the same."""
    known, jobs, paths, titles = {}, {}, {}, {}
    for path, kind, entry, _ in entries:
        if kind == "gameJournalQuest":
            jobs[path], title = {}, entry.get("title") or ""
            if game.name(title):
                titles[title[7:]] = game.name(title)
    for path, kind, entry, _ in entries:
        text = game.name(entry.get("description") or "") if kind == "gameJournalQuestObjective" else None
        if text:
            job = next(path[:size] for size in range(len(path), 0, -1) if path[:size] in jobs)
            number = known.setdefault(json.dumps(text, ensure_ascii=False), len(known))
            paths.setdefault("/".join(job), {})["/".join(path[len(job):])] = number
    return {"jobs": titles, "journal": paths, "lines": [json.loads(text) for text in known]}


def places(game, settings):
    names = {}
    for key in settings.like("Districts.Watson"):
        text = settings.field(key, "localizedName", "String")
        if game.name(text) and not settings.field(key, "enumName", "String").lower().endswith("cyberspace"):    # "Unknown"
            names[text[7:]] = game.name(text)
    return dict(sorted(names.items(), key=lambda row: int(row[0])))


def build(folder) -> dict:
    game, settings = Game(folder), Settings(Path(folder) / "r6/cache/tweakdb_ep1.bin")
    entries = list(journal(game))
    done = activities(game, entries)
    kinds = collections.Counter(kind for kind, _ in done.values())
    assert kinds == EXPECTED, kinds
    graph_files = sorted(name for name in game.files if name.endswith((".quest", ".questphase")))
    digest = hashlib.sha256("".join(game.files.pop(name) for name in graph_files).encode()).hexdigest()
    table = {part: {key: game.word(name) for key, name in words.items()} for part, words in WORDS.items()}
    table["word"]["districts"] = game.name(f"LocKey#{DISTRICTS}")
    table["districts"] = {name: game.name(settings.field(settings.key("Districts." + name.title().replace("_", "")),
                                                         "localizedName", "String")) for name in COUNTERS.values()}
    return {
        "_source": {"game": "Cyberpunk 2077", "appid": 1091500, "files": {**game.files, "r6/cache/tweakdb_ep1.bin": settings.sha256},
                    "quest_graphs": {"files": len(graph_files), "sha256_of_their_sha256": digest}},
        **table, "activities": done, "places": places(game, settings), **lines(game, entries),
    }


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    table = build(sys.argv[1])
    OUT.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{OUT}: {len(table['activities'])} activities, {len(table['places'])} places, {len(table['jobs'])} jobs, "
          f"{sum(map(len, table['journal'].values()))} objectives in {len(table['lines'])} lines")


if __name__ == "__main__":
    main()
