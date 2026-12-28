"""The parts of the website that repeat the plugin or its documents, made from the originals.

    python tools/build_site_cards.py [picks.json] [--steam "C:/Program Files (x86)/Steam"]

Without arguments, after a change of the card or of docs/supported-games*.md:
    site/plugin-card.css, site/plugin-card.js   the look of the card and the code that fits it, cut out of the plugin
    site/catalog.js                             the table of supported games in the three languages of the site

With picks.json also the demo cards out of real saves, read and worded by the plugin's own code: site/cards.js and small
copies of the pictures (site/media/<appid>/i). The list is the maintainer's own and stays out of the
repository. One entry per game:

    {"1145360": {"save": "D:/stages/hades/stage_06", "author": "caomao0424", "url": "https://github.com/...",
                 "date": "2021-05-01", "achievements": [20, 48], "hours": [23.6, 95.3]}}

An entry without an author is a save of the project's owner ("made": 1 for one played only for the tests); `achievements`
is what Steam says for that save, if known, `hours` the time for the story and for 100 % from HowLongToBeat. For a card
that names single achievements: `icons` {name: picture} and `unlocked` [names].
--steam also fills in a missing cover, logo or background from Steam's own cache of library art.
"""
import argparse
import ast
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import types

REPO = Path(__file__).resolve().parents[1]
MODULES = REPO / "plugin/py_modules"
LANGUAGES = ("en", "uk", "ru")
ICON = 96          # pixels; the demo draws a picture at 28 to 44, on sharp screens at twice that
sys.path.insert(0, str(MODULES))


def _cut(source, start, end, before=False):
    """The text from `start` up to `end`; `before` leaves the start itself out. Both have to be there exactly once."""
    if source.count(start) != 1:
        raise SystemExit(f"{start!r} is no longer unique in the plugin")
    first = source.index(start) + (len(start) if before else 0)
    return source[first:source.index(end, first)]


def _only_big_screen(css):
    """The same rules for the big screen only: every selector gets the class of that screen in front."""
    def rule(match):
        names = re.split(r",(?![^(]*\))", match[2].strip())
        return match[1] + ",".join(f".screen.pc {name.strip()}" for name in names) + "{"
    return re.sub(r"(^|\})\s*([^{}]+)\{", lambda match: ("}\n" if match[1] else "") + rule(["", "", match[2]]), css)


def plugin_look():
    """(css, js) of the card as the plugin has them: the site must not draw it from memory."""
    deck = (REPO / "plugin/dist/index.js").read_text(encoding="utf-8")
    computer = (REPO / "pc/bp_suffix.js").read_text(encoding="utf-8")
    css = _cut(deck, "const CSS = (accent, hideSteamLogo) => `", "\n`;", before=True)
    rail = _cut(deck, "const GAME_RAIL_CSS = `", "`;", before=True)
    css = css.replace("${GAME_RAIL_CSS}", rail).replace("${accent}", "var(--accent)").replace("${playBarCss()}", "")
    css = "\n".join(line for line in css.split("\n") if line.strip() and not line.startswith(("${hideSteamLogo", ".hltb-info")))
    css = re.sub(r"[ \t]*/\*.*?\*/", "", css, flags=re.S)
    hub_look = _cut(deck, "const HUB_LOOK_CSS = `", "`;\n", before=True)
    hub = hub_look + re.sub(r"/\*.*?\*/", "", _cut(computer, ".gh-fact{position:relative}", "`;"), flags=re.S)
    css = f"{css.strip()}\n{_only_big_screen(hub).strip()}\n".replace('"Motiva Sans",', '"Motiva Sans",Inter,')
    script = _cut(deck, "const FIT = {", "const PB_LABELS =").replace(f"const HUB_LOOK_CSS = `{hub_look}`;\n", "")
    script += _cut(deck, "// A dark logo is lost on the dark shade.", "// ───────────── ProtonDB")
    if "${" in css or "HUB_LOOK_CSS" in script or "\\" in css:
        raise SystemExit("the look of the card uses something this tool does not know")
    note = "Made by tools/build_site_cards.py out of the plugin itself. Do not edit by hand."
    return f"/* {note} */\n{css}", f"// {note}\n{script.strip()}\n"


def catalogue():
    """[{id, name, saves, shows, by}] from the three tables of supported games."""
    tables = []
    for suffix in ("", ".uk", ".ru"):
        rows = []
        for line in (REPO / f"docs/supported-games{suffix}.md").read_text(encoding="utf-8").splitlines():
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if not line.startswith("|") or len(cells) != 4 or not cells[1].isdigit():
                continue
            row = {"id": cells[1], "name": cells[0], "saves": int(cells[3]), "shows": cells[2]}
            author = re.search(r"\.[^.\[]*\[(@[^\]]+)\]\((https://[^)]+)\)$", row["shows"])
            if author:
                row.update(shows=row["shows"][:author.start()], by=[author[1], author[2]])
            rows.append(row)
        tables.append(sorted(rows, key=lambda row: row["id"]))
    games = [{**merged(list(versions)), **({"by": versions[0]["by"]} if "by" in versions[0] else {})} for versions in zip(*tables, strict=True)]
    return sorted(games, key=lambda game: (game["name"] if isinstance(game["name"], str) else game["name"]["en"]).casefold())


def _script(name, comment, body):
    (REPO / "site" / name).write_bytes(f"// {comment}\n{body}\n".encode("utf-8"))


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _apply_icons(data):
    """The method of the plugin that gives every fact its picture; main.py itself needs the loader of Decky."""
    tree = ast.parse((REPO / "plugin/main.py").read_text(encoding="utf-8"))
    method = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "_apply_icons")
    names = {"os": os, "DATA": str(data)}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "main._apply_icons", "exec"), names)
    manifest = json.loads(Path(data, "icons/manifest.json").read_text(encoding="utf-8"))
    plugin = types.SimpleNamespace(_icon_map=lambda: manifest, _plugin_dir=lambda: str(REPO / "plugin"))
    return lambda card, appid: names["_apply_icons"](plugin, card, [int(appid)])


def plugin_card(appid, save, language, data, icons):
    """{title, sub, detail, facts} as the card in Steam has them; `off` marks the facts that wait for the player to switch them on."""
    import card_layout
    import deck_saves
    import hubcard
    import reader_sandbox
    os.environ["CONTINUE_LANG"] = language
    was = reader_sandbox.read_card
    reader_sandbox.read_card = lambda slug, _appid: importlib.import_module("ddsaves." + slug).read(save)
    try:
        read = deck_saves.read(int(appid), str(data))
    finally:
        reader_sandbox.read_card = was
    if not read or read.get("error") or not (read.get("facts") or read["save"].get("place") or read["save"].get("chapter")):
        raise SystemExit(f"{appid}: no card from {save}: {(read or {}).get('error') or 'nothing to show'}")
    block = hubcard.block_from_save(read["save"]) or {}
    card = {"facts": read["facts"]}
    icons(card, appid)
    everything, usual = (card_layout.apply_card_layout(card, appid, data, {"card_details": details})["facts"] for details in ("all", "main"))
    shown = {fact["id"] for fact in usual}
    return {**{line: block.get(line) or "" for line in ("title", "sub", "detail")},
            "facts": [{**fact, "off": fact["id"] not in shown} for fact in everything]}


class Pictures:
    """Small copies of the pictures a card uses, in the folders of the site."""

    def __init__(self, media, data):
        self.media, self.data, self.used, self.glyphs = Path(media), Path(data), set(), {}

    def add(self, icon, appid):
        """The copy below site/media, the name of a drawing in GLYPHS, or None when the fact has no picture."""
        if icon and not icon.startswith("img:"):
            drawing = REPO / "plugin/assets/icons" / f"{icon}.svg"
            if not drawing.is_file():
                return None
            self.glyphs[icon] = drawing.read_text(encoding="utf-8").strip()
            return icon
        source = self.data / icon[4:].split("?")[0] if icon else None
        if not source or not source.is_file():
            return None
        target = f"{appid}/i/{source.name}"
        if target not in self.used:
            self.used.add(target)
            self._copy(source, self.media / target)
        return target

    def steam(self, source, appid):
        """The picture of an achievement."""
        source = Path(source)
        self.used.add(target := f"{appid}/i/{source.stem}.png")
        self._copy(source, self.media / target)
        return target

    @staticmethod
    def _copy(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix.lower() == ".svg":
            shutil.copyfile(source, target)
            return
        from PIL import Image
        picture = Image.open(source).convert("RGBA")
        picture.thumbnail((ICON, ICON), Image.Resampling.LANCZOS)
        red, green, blue, alpha = picture.split()
        if all(channel.getextrema()[0] >= 250 for channel in (Image.composite(c, Image.new("L", c.size, 255), alpha) for c in (red, green, blue))):
            picture = Image.merge("LA", (Image.new("L", alpha.size, 255), alpha))
        else:
            picture = picture.quantize(128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        picture.save(target, optimize=True)

    def forget_the_rest(self, appids):
        """Copies of an earlier run that no card uses any more."""
        folders = [self.media / appid / "i" for appid in appids]
        for path in [path for folder in folders if folder.is_dir() for path in folder.iterdir()]:
            if path.relative_to(self.media).as_posix() not in self.used:
                path.unlink()


def site_facts(facts, pictures, appid, pick):
    """The facts as the page of the site draws them, one row for every group of counters. The plugin takes the pictures of
    achievements from Steam at run time; here they come from the pick."""
    out, steam_icons, unlocked = [], pick.get("icons") or {}, pick.get("unlocked") or ()
    for fact in facts:
        if fact["id"] == "achievements" and pick.get("achievements"):   # the plugin shows Steam's own count in its place
            continue
        same = {"id": fact["id"], **({"off": 1} if fact.get("off") else {})}
        if fact.get("people"):
            out.append({**same, "label": fact["label"], "value": fact.get("value") or "",
                        "people": [{"name": person["name"], "icon": pictures.add(person.get("icon"), appid),
                                    **({} if person.get("alive") else {"dead": 1})} for person in fact["people"]]})
            continue
        if fact.get("groups"):
            for group in fact["groups"]:
                cells = [{"icon": pictures.steam(steam_icons[cell["ach_key"]], appid) if cell.get("ach_key") in steam_icons
                          else pictures.add(cell.get("icon"), appid), "name": cell["name"], "value": cell.get("value") or "",
                          **({"got": 1} if cell.get("ach_key") in unlocked else {}),
                          **{key: cell[key] for key in ("done", "total") if cell.get(key) is not None}}
                         for cell in group["people"] if not cell.get("ach_key") or cell["ach_key"] in steam_icons]
                if cells:
                    out.append({**same, "label": group["label"], "cells": cells, **({"wide": 1} if group.get("wide") else {}),
                                **({"kind": group["kind"]} if group.get("kind") != "fav" else {})})
            continue
        out.append({**same, "icon": pictures.add(fact.get("icon"), appid), "label": fact["label"], "value": fact["value"],
                    **({"full": 1} if fact.get("full") else {})})
    return out


def merged(versions):
    """One value for all languages where they agree, {"en": ..., "uk": ..., "ru": ...} where they do not."""
    first = versions[0]
    if all(version == first for version in versions):
        return first
    if all(isinstance(version, dict) for version in versions):
        keys = dict.fromkeys(key for version in versions for key in version)
        return {key: merged([version.get(key) for version in versions]) for key in keys}
    if all(isinstance(version, list) and len(version) == len(first) for version in versions):
        return [merged(list(row)) for row in zip(*versions)]
    if any(isinstance(version, (dict, list)) for version in versions):
        raise SystemExit(f"the languages give different cards: {versions}"[:400])
    return dict(zip(LANGUAGES, versions))


def achievements(icons, pictures, appid, count):
    """Steam's own count, which the plugin puts after the facts of the save."""
    from ddsaves import _common
    fact = {"id": "achievements", "icon": "trophy", "label": _common.select(_common.labels()["labels"]["achievements"])}
    card = {"facts": [fact]}
    icons(card, appid)
    percent = 100 if count[0] >= count[1] else min(99, round(count[0] * 100 / count[1]))
    return {"id": fact["id"], "icon": pictures.add(card.get("ach_icon") or fact["icon"], appid), "label": fact["label"],
            "value": f"{count[0]} / {count[1]} · {percent}%"}


def line(media, appid):
    """{accent, rail}: the colour of the game and the picture of its line beside the card."""
    row = json.loads((REPO / "plugin/assets/game_styles.json").read_text(encoding="utf-8"))[appid]
    source = REPO / "plugin/assets" / (row.get("rail") or row["ornament"])
    target = Path(media, appid, "rail" + source.suffix)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return {"accent": row["accent"], "rail": target.name}


def build(picks, media):
    """({appid: card}, {name: drawing}); the pictures are copied on the way."""
    import card_layout
    import public_game_assets
    cards = {}
    with tempfile.TemporaryDirectory() as folder:
        public_game_assets.seed_game_icons(REPO / "plugin/assets/game_icons", folder)
        icons, pictures = _apply_icons(folder), Pictures(media, folder)
        for appid, pick in picks.items():
            versions = []
            for language in LANGUAGES:
                card = plugin_card(appid, pick["save"], language, folder, icons)
                played = [fact["value"] for fact in card["facts"] if fact.get("id") in card_layout.PLAYTIME_FACT_IDS]
                facts = site_facts(card["facts"], pictures, appid, pick)
                if pick.get("achievements"):
                    facts.append(achievements(icons, pictures, appid, pick["achievements"]))
                versions.append({**card, "facts": facts, **({"played": played[0]} if played else {})})
            source = {key: pick[key] for key in ("author", "url", "date", "made") if pick.get(key)}
            cards[appid] = {**line(media, appid), **merged(versions), "hours": pick.get("hours") or [], "source": source}
        pictures.forget_the_rest(picks)
    return cards, pictures.glyphs


def library_art(steam, media, appids, names):
    """Cover, logo and background that a game of the site still lacks."""
    from PIL import Image
    cache = Path(steam, "appcache/librarycache")
    wanted = {"cover.jpg": (("library_600x900.jpg", "library_capsule.jpg"), (300, 450)),
              "logo.png": (("logo.png",), (560, 240)), "poster.jpg": (("library_hero.jpg",), (1600, 900))}
    for appid in appids:
        for name, (sources, size) in ((name, wanted[name]) for name in names):
            target = Path(media, appid, name)
            if target.is_file():
                continue
            found = [path for source in sources for path in (cache / appid / source, *sorted((cache / appid).glob(f"*/{source}"))) if path.is_file()]
            if not found:
                print(f"{appid}: Steam has no {name}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            picture = Image.open(found[0])
            picture.thumbnail(size, Image.Resampling.LANCZOS)
            if name.endswith(".png"):
                picture.save(target, optimize=True)
            else:
                picture.convert("RGB").save(target, quality=84, optimize=True, progressive=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("picks", type=Path, nargs="?")
    parser.add_argument("--steam", type=Path)
    args = parser.parse_args()
    media = REPO / "site/media"
    css, script = plugin_look()
    (REPO / "site/plugin-card.css").write_bytes(css.encode("utf-8"))
    (REPO / "site/plugin-card.js").write_bytes(script.encode("utf-8"))
    games = catalogue()
    _script("catalog.js", "Made by tools/build_site_cards.py from docs/supported-games*.md. Do not edit by hand.",
            "const CATALOG = [\n" + "".join(f"  {_json(game)},\n" for game in games) + "];")
    print(f"{len(games)} games in the catalogue")
    if args.steam:
        library_art(args.steam, media, [game["id"] for game in games], ["cover.jpg"])
    if not args.picks:
        return
    picks = json.loads(args.picks.read_text(encoding="utf-8"))
    cards, glyphs = build(picks, media)
    if args.steam:
        library_art(args.steam, media, picks, ["cover.jpg", "logo.png", "poster.jpg"])
    _script("cards.js", "Made by tools/build_site_cards.py: real saves, read and worded by the plugin itself. Do not edit by hand.",
            "const CARDS = {\n" + "".join(f"  {_json(appid)}: {_json(card)},\n" for appid, card in cards.items()) + "};\n"
            f"const GLYPHS = {_json(dict(sorted(glyphs.items())))};")
    print(f"{len(cards)} cards, {len(list(media.glob('*/i/*')))} pictures")


if __name__ == "__main__":
    main()
