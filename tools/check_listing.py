"""What plugin catalogs read from the Deck ZIP: DeckyHub matches installed copies and offers updates by these fields.

Rules: https://github.com/mazillka/deckyhub-registry/blob/main/PLUGIN_AUTHORS.md
Usage: python tools/check_listing.py dist/continue-deck-0.3.0.zip --tag v0.3.0
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import zipfile

REPOSITORY = "https://github.com/Alexsander720/continue"
RAW = "https://raw.githubusercontent.com/Alexsander720/continue/main/"
ROOT = Path(__file__).resolve().parents[1]


def problems(archive: Path, tag: str = "", root: Path = ROOT) -> list[str]:
    found = []
    if not re.fullmatch(r"continue-deck-\d+\.\d+\.\d+(?:-r\d+)?\.zip", archive.name):
        found.append(f"{archive.name}: the listing takes the ZIP whose name starts with continue-deck")
    with zipfile.ZipFile(archive) as zipped:
        names = zipped.namelist()
        tops = {name.split("/", 1)[0] for name in names}
        if tops != {"Continue"}:
            found.append(f"one top folder expected, found {sorted(tops)}")
        missing = [name for name in ("plugin.json", "package.json", "main.py", "dist/index.js", "LICENSE")
                   if "Continue/" + name not in names]
        if missing:
            return found + ["missing " + ", ".join(missing)]
        plugin = json.loads(zipped.read("Continue/plugin.json"))
        package = json.loads(zipped.read("Continue/package.json"))
    if plugin.get("name") != "Continue" or not isinstance(plugin.get("flags"), list):
        found.append("plugin.json must keep the name Continue and a flags list")
    if package.get("repository") != REPOSITORY:
        found.append(f"package.json must declare {REPOSITORY}")
    version = package.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version) or version.startswith("0.0."):
        found.append(f"version {version!r} is not a release version")
    if tag and tag != f"v{version}":
        found.append(f"tag {tag} differs from version {version}: the same update would be offered forever")
    publish = plugin.get("publish") or {}
    if not str(publish.get("description") or "").strip():
        found.append("publish.description is empty")
    image = str(publish.get("image") or "")
    if not image.startswith(RAW) or not (root / image[len(RAW):]).is_file():
        found.append(f"publish.image must point to a picture in this repository, got {image!r}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--tag", default="")
    args = parser.parse_args()
    found = problems(args.archive, args.tag)
    print("\n".join("PROBLEM: " + line for line in found) or f"{args.archive.name}: listing fields OK")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
