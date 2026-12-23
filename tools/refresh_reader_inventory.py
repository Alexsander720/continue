"""Rewrite tests/pc/r14_reader_icons.json: which facts and counters every reader really shows.

The test beside that file then checks that each of them has a picture in the package. Real saves never live in the
repository, so the list of them is given from outside: a JSON file {"<slug>": ["<path of a save>", ...]}.

    python tools/refresh_reader_inventory.py --stages /path/to/stages.json            # print what would change
    python tools/refresh_reader_inventory.py --stages /path/to/stages.json --write

A game without saves on this machine keeps its row; only the hash of its reader is renewed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "plugin/py_modules"
TARGET = ROOT / "tests/pc/r14_reader_icons.json"


def _person(person: dict) -> dict:
    return {key: person[key] for key in ("key", "name", "icon", "icon_rel", "ach_key") if person.get(key)}


def _merge(rows: list[dict], person: dict) -> None:
    if person and all(row.get("key") != person.get("key") for row in rows):
        rows.append(person)


def collect(facts: list[dict], seen: dict[str, dict]) -> None:
    """Union over all saves of a game: a fact that appears in one save only still needs its picture."""
    for fact in facts:
        key = str(fact.get("id") or fact.get("label"))
        row = seen.setdefault(key, {k: fact[k] for k in ("id", "label", "icon") if fact.get(k)})
        for person in fact.get("people") or []:
            _merge(row.setdefault("people", []), _person(person))
        for group in fact.get("groups") or []:
            groups = row.setdefault("groups", [])
            same = next((g for g in groups if g["label"] == group.get("label")), None)
            if same is None:
                same = {"kind": group.get("kind"), "label": group.get("label"), "people": []}
                groups.append(same)
            for person in group.get("people") or []:
                _merge(same["people"], _person(person))


def build(stages: dict[str, list[str]], old: dict) -> dict:
    os.environ["CONTINUE_LANG"] = "en"
    sys.path.insert(0, str(MODULES))
    import importlib

    import deck_saves
    out = {}
    order = [a for a in old if int(a) in deck_saves.READERS] + [str(a) for a in deck_saves.READERS if str(a) not in old]
    for appid in order:
        slug = deck_saves.READERS[int(appid)].slug
        digest = hashlib.sha256((MODULES / "ddsaves" / f"{slug}.py").read_bytes()).hexdigest()
        paths = [Path(p) for p in stages.get(slug, []) if Path(p).exists()]
        row = {"slug": slug, "reader_sha256": digest}
        if not paths:
            if appid not in old:
                print(f"{slug}: no saves here and no row yet, skipped")
                continue
            out[appid] = {**old[appid], **row}
            continue
        module, seen, positive = importlib.import_module("ddsaves." + slug), {}, 0
        for path in paths:
            facts = module.read(path).get("facts") or []
            positive += bool(facts)
            collect(facts, seen)
        out[appid] = {**row, "facts": list(seen.values()), "stages": len(paths), "positive": positive}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stages", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    old = json.loads(TARGET.read_text(encoding="utf-8"))
    new = build(json.loads(args.stages.read_text(encoding="utf-8")), old)
    for appid, row in new.items():
        before = {f.get("id") or f.get("label") for f in old.get(appid, {}).get("facts", [])}
        after = {f.get("id") or f.get("label") for f in row["facts"]}
        counts = tuple(old.get(appid, {}).get(k) for k in ("stages", "positive"))
        notes = [f"+{', '.join(map(str, sorted(after - before)))}"] if after - before else []
        notes += [f"-{', '.join(map(str, sorted(before - after)))}"] if before - after else []
        notes += [f"saves {counts} -> {(row['stages'], row['positive'])}"] if counts != (row["stages"], row["positive"]) else []
        if notes:
            print(row["slug"], "; ".join(notes))
    if args.write:
        TARGET.write_bytes((json.dumps(new, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(("written" if args.write else "not written") + f": {len(new)} games")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
