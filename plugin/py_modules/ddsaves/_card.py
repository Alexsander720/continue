"""Helper for readers: facts that remember which proven field they show.

    F = Facts()
    F.sfact("max_health", "mask", "Маски", masks)      # the label is looked up in data/_labels.json
    return finish({... "facts": F.items, "fact_sources": F.sources, ...}, path)
"""
import sys

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from ddsaves._common import dur, empty, fact, finish, num  # noqa: E402,F401


class Facts:
    def __init__(self):
        self.items, self.sources = [], {}

    def sfact(self, field, icon, label, value):
        item = fact(icon, label, value, id=field)
        self.items.append(item)
        self.sources[item["label"]] = field
