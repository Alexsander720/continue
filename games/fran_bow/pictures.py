"""Take the pictures of the things that fit into Fran's purse from the user's own copy of Fran Bow.

    python games/fran_bow/pictures.py "<Steam library>/steamapps/common/Fran Bow"

Needs UnityPy and Pillow (only this generator, never the plugin). The inventory manager links every thing to the picture
the game draws in the purse; the empty border is cut off. Run tables.py first: only things named there get a picture.
"""
import argparse
import json
from pathlib import Path

import tables

OUTPUT = tables.ROOT / "plugin/py_modules/ddsaves/data/fran_bow_icons"
SIZE = 64


class Links(tables.Fields):
    """The same fields, but links to other objects are written down."""

    def __init__(self, blob, at):
        super().__init__(blob, at)
        self.links = []

    def link(self):
        self.links.append(self._take("<iq", 12))


def linked_pictures(blob):
    """{id of the thing: number of its picture inside resources.assets}"""
    fields = Links(blob, tables.after_name(blob, "Fran Bow_InventoryManager"))

    def one():
        fields.links = []
        item = tables._item(fields)
        return item["id"], fields.links[0]
    return {str(number): path for number, (file, path) in fields.many(one) if file == 0 and path}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    import UnityPy
    from PIL import Image
    source = args.game_dir / "Fran Bow_Data/resources.assets"
    names = json.loads(tables.OUTPUT.read_text(encoding="utf-8"))["items"]
    pictures = {number: path for number, path in linked_pictures(tables.read_file(source)).items() if number in names}
    if missing := names.keys() - pictures.keys():
        raise SystemExit("no picture for " + ", ".join(sorted(missing)))
    wanted, found = set(pictures.values()), {}
    for item in UnityPy.load(str(source)).objects:
        if item.type.name == "Texture2D" and item.path_id in wanted:
            picture = item.read().image.convert("RGBA")
            picture = picture.crop(picture.getchannel("A").point(lambda a: 255 * (a > 8)).getbbox())
            picture.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
            found[item.path_id] = picture.quantize(255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    args.output.mkdir(parents=True, exist_ok=True)
    for number, path in pictures.items():
        found[path].save(args.output / f"item_{number}.png", optimize=True)
    print(f"{len(pictures)} pictures")


if __name__ == "__main__":
    main()
