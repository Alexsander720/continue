"""Build a Continue? scene pack from a scene.json folder: python tools/make_scene_pack.py <folder> [--out <dir>]

The folder holds scene.json and the videos it names. The result is continue-scene-<appid>-<id>-<version>.zip; put it in
Downloads and import it from the game's background settings. Only share footage you have the right to share.
"""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin" / "py_modules"))
import scene_packs


def build(folder, out):
    folder, out = Path(folder), Path(out)
    manifest = folder / scene_packs.MANIFEST
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"))
    pack = scene_packs.validate(spec)
    files = {name: scene_packs._is_video for scene in pack["scenes"] for name in scene["files"].values()}
    files.update({scene["preview"]: scene_packs._is_image for scene in pack["scenes"] if scene.get("preview")})
    for name, check in files.items():
        with open(folder / name, "rb") as source:
            if not check(source.read(16), name):
                raise ValueError(f"{name}: the content does not match the extension")
    version = str(spec.get("version") or 1)
    if not re.fullmatch(r"[A-Za-z0-9.]{1,20}", version):
        raise ValueError("version")
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"continue-scene-{pack['appid']}-{pack['id']}-{version}.zip"
    partial = target.with_suffix(".part")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_STORED, allowZip64=True) as z:   # video does not compress
        z.write(manifest, scene_packs.MANIFEST)
        for name in sorted(files):
            z.write(folder / name, name)
    partial.replace(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    try:
        print(build(args.folder, args.out))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Scene pack rejected: {error}")
