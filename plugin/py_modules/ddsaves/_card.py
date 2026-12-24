"""Helper for readers: facts that remember which proven field they show.

    F = Facts()
    F.sfact("max_health", "mask", "Маски", masks)      # the label is looked up in data/_labels.json
    F.counters("found", "Collectibles", [("thermos", "Coffee thermoses", 41, 100)])   # one row of small pictures
    return finish({... "facts": F.items, "fact_sources": F.sources, ...}, path)
"""
import sys

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from ddsaves._common import dur, empty, fact, finish, num  # noqa: E402,F401


class Facts:
    def __init__(self):
        self.items, self.sources = [], {}

    def sfact(self, field, icon, label, value, source=None):
        """`source` names the proven field when the fact has an id of its own."""
        item = fact(icon, label, value, id=field)
        self.items.append(item)
        self.sources[field] = source or field

    def counters(self, id, label, cells):
        """One row of small pictures with a number under each, the way the favors of God of War are shown.

        A cell is (key, name, done) or (key, name, done, total): the key finds the picture in
        assets/game_icons/manifest.json, the name is what the tooltip and a screen reader say.
        """
        people = []
        for key, name, done, *rest in cells:
            total = rest[0] if rest else None
            people.append({"key": key, "name": name, "done": done, "total": total,
                           "value": f"{num(done)}/{num(total)}" if total else num(done)})
            self.sources[key] = key
        if people:
            self.items.append({"id": id, "groups": [{"kind": "fav", "label": label, "people": people}]})
