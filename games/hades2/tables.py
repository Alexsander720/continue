"""Build the minimal Hades II runtime table from local HelpText SJSON files or a staged extraction."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugin/py_modules"))
from ddsaves._common import calm
from ddsaves._engines import bounded_read_bytes

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

SOURCES = {
    "en": "en",
    "ru": "ru",
    "uk": "uk",
    "de": "de",
    "es": "es",
    "pt-br": "pt-BR",
    "zh-cn": "zh-CN",
}

LOCATIONS = (
    "Location_Home",
    "Location_BiomeF",
    "Location_BiomeF_Dream",
    "Location_BiomeG",
    "Location_BiomeG_Dream",
    "BiomeH_Short",
    "BiomeH_Short_DreamRun",
    "Location_BiomeI",
    "Location_BiomeI_Dream",
    "BiomeN_Short",
    "BiomeN_Short_DreamRun",
    "BiomeO_Short",
    "BiomeO_Short_DreamRun",
    "BiomeP_Short",
    "BiomeP_Short_DreamRun",
    "BiomeQ_Short",
    "Location_SurfaceMisc_Short",
    "Location_Secret",
    "Location_Secret_Dream",
    "Location_BiomeC",
    "Location_BiomeC_Dream",
    "Location_BiomeAnomaly",
    "Location_BiomeDream",
)

WEAPONS = {
    "Staff": "HiddenAspectRevealed_Staff",
    "Dagger": "HiddenAspectRevealed_Dagger",
    "Torch": "HiddenAspectRevealed_Torch",
    "Axe": "HiddenAspectRevealed_Axe",
    "Lob": "HiddenAspectRevealed_Lob",
    "Suit": "HiddenAspectRevealed_Suit",
}

LABELS = {
    "weapon": "WeaponSet",
    "arcana": "TraitTray_Category_MetaUpgrades",
    "fear": "ShrinePoints",
    "kudos": "CosmeticsPoints",
}


def _sjson_unescape(value: str) -> str:
    return (
        value.replace(r"\"", '"')
        .replace(r"\\", "\\")
        .replace(r"\n", "\n")
        .replace(r"\t", "\t")
        .replace(r"\'", "'")
    )


def extract(game_dir):
    strings, sources = {}, []
    for language, code in SOURCES.items():
        relative = f"Content/Game/Text/{code}/HelpText.{code}.sjson"
        raw = bounded_read_bytes(Path(game_dir) / relative)
        text = re.sub(
            r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\n]*',
            lambda m: m[0] if m[0].startswith('"') else " ",
            raw.decode("utf-8-sig"),
            flags=re.S,
        )
        pairs = re.findall(
            r'\bId\s*=\s*"((?:\\.|[^"\\])*)"\s+DisplayName\s*=\s*"((?:\\.|[^"\\])*)"',
            text,
        )
        strings[language] = {_sjson_unescape(k): _sjson_unescape(v).strip() for k, v in pairs}
        sources.append({"language": language, "path": relative, "sha256": hashlib.sha256(raw).hexdigest()})
    return {"strings": strings, "sources": sources}


def subset(extracted):
    def localized(key):
        values = {code: extracted["strings"][code][key] for code in SOURCES}
        if any(not isinstance(v, str) or not v.strip() for v in values.values()):
            raise ValueError(f"missing official text for {key}")
        return values

    return {
        "locations": {key: {code: calm(name) for code, name in localized(key).items()} for key in LOCATIONS},
        "weapons": {key: localized(source) for key, source in WEAPONS.items()},
        "labels": {key: localized(source) for key, source in LABELS.items()},
        "_source": {"files": extracted["sources"], "fallbacks": {}},
    }


def write_runtime(data, output, game_dir=None):
    output = Path(os.path.abspath(output))
    if game_dir and output.resolve().is_relative_to(Path(game_dir).resolve()):
        raise ValueError("output must be outside game files")
    for part in (output, *output.parents):
        if part.exists() or part.is_symlink():
            if part.is_symlink() or _is_reparse_link(part.lstat()):
                raise ValueError("linked output")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path, nargs="?")
    parser.add_argument("--extract", type=Path, help="previous local extraction with SHA-256 provenance")
    parser.add_argument(
        "--runtime-output",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "plugin/py_modules/ddsaves/data/hades2.json",
    )
    parser.add_argument(
        "--local-copy",
        type=Path,
        default=Path(__file__).resolve().parent / "data/hades2.json",
    )
    args = parser.parse_args()
    if not args.game_dir and not args.extract:
        parser.error("provide game_dir or --extract")
    data = json.loads(bounded_read_bytes(args.extract)) if args.extract else extract(args.game_dir)
    built = subset(data)
    write_runtime(built, args.runtime_output, args.game_dir)
    if args.local_copy:
        write_runtime(built, args.local_copy, args.game_dir)


if __name__ == "__main__":
    main()
