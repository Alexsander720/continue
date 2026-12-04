"""Extract three selected I2 terms from the user's installed resources.assets.

Stdlib only; no Unity/game code is loaded. The unique serialized I2Languages
name anchors the source, and every term/language is traversed structurally.
Only selected labels are written. Ukrainian uses verbatim English because the
shipped source has no uk language. Full archives must remain local.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
TERMS = {"day": "UI/Day", "followers": "Inventory/FOLLOWERS", "play_seconds": "UI/Generic/Playtime"}
MAX_BYTES = 64 * 1024 * 1024


class Cursor:
    def __init__(self, data, pos):
        self.data, self.pos = data, pos

    def number(self):
        if self.pos + 4 > len(self.data):
            raise ValueError("truncated I2 data")
        v = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return v

    def count(self, cap=200_000):
        n = self.number()
        if n > cap:
            raise ValueError("I2 count bound")
        return n

    def string(self):
        n = self.count(MAX_BYTES)
        if self.pos + n > len(self.data):
            raise ValueError("truncated I2 string")
        value = self.data[self.pos:self.pos + n].decode("utf-8")
        self.pos = (self.pos + n + 3) & ~3
        return value

    def strings(self):
        return [self.string() for _ in range(self.count(128))]


def bounded(path):
    if any(p.is_symlink() or _is_reparse_link(p.lstat()) for p in (path, *path.parents)):
        raise ValueError("linked game source")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("game source size bound")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("game source size bound")
    return data


def generate(game_files):
    root = Path(game_files)
    data_dir = root / "Cult Of The Lamb_Data"
    resources = bounded(data_dir / "resources.assets")
    assembly = bounded(data_dir / "Managed/Assembly-CSharp.dll")
    marker = b"\x0b\0\0\0I2Languages\0"
    at = resources.find(marker)
    if at < 0 or resources.find(marker, at + 1) != -1:
        raise ValueError("unique I2Languages source not found")
    cursor = Cursor(resources, at + len(marker) + 12)
    selected = {}
    term_count = cursor.count()
    for _ in range(term_count):
        key = cursor.string()
        cursor.number()  # eTermType
        translations = cursor.strings()
        flags = cursor.count(128)
        cursor.pos = (cursor.pos + flags + 3) & ~3
        cursor.strings()  # obsolete Languages_Touch
        if key in TERMS.values():
            if key in selected and selected[key] != translations:
                raise ValueError("ambiguous selected term")
            selected[key] = translations
    cursor.number()  # CaseInsensitiveTerms (aligned bool)
    cursor.number()  # MissingTranslationAction
    cursor.string()  # mTerm_AppName
    languages = []
    for _ in range(cursor.count(128)):
        name, code = cursor.string(), cursor.string()
        flags = cursor.number()
        languages.append((name, code.lower(), flags))
    indices = {code: i for i, (_, code, flags) in enumerate(languages) if code and not flags & 1}
    labels = {}
    for field, term in TERMS.items():
        values = selected[term]
        labels[field] = {}
        for code in LANGUAGES:
            source_code = code if code in indices else "en"
            text = values[indices[source_code]]
            if not text or "<" in text or "{" in text:
                raise ValueError("selected label is empty or requires rendering")
            labels[field][code] = text
    return {
        "_source": {
            "resources": {"file": "Cult Of The Lamb_Data/resources.assets", "sha256": hashlib.sha256(resources).hexdigest()},
            "assembly": {"file": "Cult Of The Lamb_Data/Managed/Assembly-CSharp.dll", "sha256": hashlib.sha256(assembly).hexdigest()},
            "object": "I2Languages", "name_offset": at, "term_count": term_count,
            "terms": TERMS, "available_languages": sorted(indices),
            "fallbacks": {code: "en" for code in LANGUAGES if code not in indices},
        },
        "labels": labels,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = generate(args.game_files)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
