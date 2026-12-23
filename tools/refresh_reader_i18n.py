"""Extend selected public reader leaves from an installed game's own assets.

Usage: python tools/refresh_reader_i18n.py inscryption --game-root <directory> --write
Without --write, verify the extraction and print coverage without changing tables.
Only the already-selected card strings are retained. Game files are opened read-only.
Authoring dependencies: UnityPy (Unity), pyooz (Oodle), lz4 (DSAR).
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import struct

from i18n_assets import Dsar, Pak, dat1_sections, file_sha256, locres, sha256

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "plugin/py_modules/ddsaves/data"
TARGETS = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")


def pointer(doc, path):
    for part in path.strip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    return doc


def esc(key):
    return str(key).replace("~", "~0").replace("/", "~1")


class Table:
    def __init__(self, name):
        self.path = DATA / (name + ".json")
        self.doc = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(self.doc.get("_source"), dict):
            self.doc["_source"] = {"legacy": self.doc.get("_source")}
        self.source = self.doc["_source"]
        self.source.setdefault("resources", {})
        self.source.setdefault("i18n", {})
        self.counts = Counter()

    def resource(self, **record):
        key = sha256(json.dumps(record, sort_keys=True).encode())[:16]
        self.source["resources"][key] = record
        return key

    def add(self, path, leaf, code, text, resource, key):
        # Existing EN/RU values remain byte-for-byte unchanged, including legacy
        # morphology/formatting. They never become anchors for invented strings.
        if not text or not text.strip():
            return
        if code in leaf and leaf[code] != text:
            if code not in ("en", "ru"):
                raise ValueError(f"Conflicting existing translation: {path}/{code}")
            return
        if code not in leaf:
            self.counts[code] += 1
        leaf[code] = text
        self.source["i18n"][path + "/" + code] = {"resource": resource, "key": key}

    def finish(self, write):
        self.source["generator_7lang"] = "tools/refresh_reader_i18n.py"
        if write:
            pretty = self.path.stem in ("sally_face", "card_names", "life_is_strange_double_exposure")
            options = {"indent": 2} if pretty else {"separators": (",", ":")}
            self.path.write_text(json.dumps(self.doc, ensure_ascii=False, **options) + "\n", encoding="utf-8", newline="\n")
        print(self.path.relative_to(ROOT).as_posix(), "added", dict(self.counts))


def unity_asset(root, relative):
    import UnityPy
    path = root / relative
    return UnityPy.load(str(path)), {"file": relative, "sha256": file_sha256(path)}


def unity_objects(root, folder, names, class_name):
    """(asset name, path id) of every object of one script class, read from the raw objects: release builds carry no type trees."""
    import UnityPy
    env = UnityPy.load(*[str(root / folder / name) for name in ("globalgamemanagers.assets", *names)])
    scripts = {(obj.assets_file.name, obj.path_id): obj.read().m_ClassName for obj in env.objects if obj.type.name == "MonoScript"}
    found = []
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        file_id, script = struct.unpack_from("<iq", raw, 16)
        owner = obj.assets_file.name if file_id == 0 else Path(obj.assets_file.externals[file_id - 1].path).name
        if scripts.get((owner, script)) == class_name:
            found.append((unity_string(raw, 28)[0], obj.path_id))
    return sorted(found)


def inscryption(root, write):
    table = Table("inscryption")
    env, record = unity_asset(root, "Inscryption_Data/resources.assets")
    languages = {"Russian": "ru", "German": "de", "Spanish": "es",
                 "BrazilianPortuguese": "pt-br", "ChineseSimplified": "zh-cn"}
    assets = {}
    for obj in env.objects:
        if obj.type.name != "TextAsset":
            continue
        asset = obj.read()
        if asset.m_Name not in languages:
            continue
        text = asset.m_Script
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        rows = {}
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=";"):
            if len(row) == 3 and row[0]:
                rows.setdefault(row[0], []).append(row[1:])
        resource = table.resource(**record, text_asset=asset.m_Name, path_id=obj.path_id,
                                  resource_sha256=sha256(text.encode("utf-8")))
        assets[languages[asset.m_Name]] = (resource, rows, obj.path_id, asset.m_Name)
    # Reuse the accepted CSV IDs, rather than matching translated words.
    anchors = list(table.source["i18n"].items())
    for dest, source in anchors:
        if not dest.endswith("/en"):
            continue
        match = re.search(r"/csv_id:(.*)/column:", source["key"])
        if not match:
            continue
        key = match[1]
        leaf = pointer(table.doc, dest.rsplit("/", 1)[0])
        for code, (resource, rows, pid, name) in assets.items():
            if key not in rows:
                continue
            def highlighted(text):
                match = re.search(r"\[c:bR\](.*?)\[c:\]", text)
                return match[1].rstrip(".。") if match else None

            region = dest.startswith("/regions/")
            matches = {translated for en, translated in rows[key]
                       if leaf.get("en") == (highlighted(en) if region else en)}
            if len(matches) != 1:
                raise ValueError(f"Missing or ambiguous English CSV anchor: {dest}")
            translated = matches.pop()
            if region:
                translated = highlighted(translated)
            table.add(dest.rsplit("/", 1)[0], leaf, code, translated, resource,
                      f"TextAsset:{name}/path_id:{pid}/csv_id:{key}/column:{code}" +
                      ("/span:color_highlight/trim:terminal_period" if region else ""))
    # The total of conquered starter decks: the game keeps one StarterDeckInfo per deck.
    decks = unity_objects(root, "Inscryption_Data", ["resources.assets"], "StarterDeckInfo")
    table.doc["starter_decks"] = [name for name, _ in decks]
    table.source["starter_decks"] = {"resource": table.resource(**record), "class": "StarterDeckInfo",
                                     "path_ids": [path_id for _, path_id in decks]}
    table.finish(write)


def unity_string(data, pos):
    size = struct.unpack_from("<i", data, pos)[0]
    if not 0 <= size <= 1024 * 1024 or pos+4+size > len(data):
        raise ValueError("Invalid Unity string")
    text = data[pos+4:pos+4+size].decode("utf-8")
    return text, (pos+4+size+3) & ~3


def sally_face(root, write):
    table = Table("sally_face")
    env, record = unity_asset(root, "Sally Face_Data/resources.assets")
    speech = None
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        if b"Sally Face Game_SpeechManager" in raw[:100]:
            if speech is not None:
                raise ValueError("Ambiguous SpeechManager")
            speech = (obj.path_id, raw)
    if speech is None:
        raise ValueError("SpeechManager not installed")
    pid, raw = speech
    # Read the manager's serialized language list, including its source spelling.
    header = struct.pack("<ii", 12, 7) + b"English\0"
    start = raw.rfind(header)
    if start < 0:
        raise ValueError("Language list not found")
    pos = start+4
    language_names = []
    for _ in range(12):
        text, pos = unity_string(raw, pos)
        language_names.append(text)
    expected = ["English", "Русский", "Português (BR)", "Deutsch", "Italiano",
                "繁體中文 ", "Français", "Español", "Simplified Chinese", "Japanese", "Korean", "Polish"]
    if language_names != expected:
        raise ValueError("SpeechManager language order changed")
    codes = {1: "ru", 2: "pt-br", 3: "de", 7: "es", 8: "zh-cn"}
    resource = table.resource(**record, path_id=pid, mono_behaviour="Sally Face Game_SpeechManager",
                              resource_sha256=sha256(raw), language_list_offset=start,
                              languages=language_names)

    def translations(english, russian, expected_kind):
        needle = struct.pack("<i", len(english.encode("utf-8"))) + english.encode("utf-8")
        pos = 0
        candidates = []
        while (pos := raw.find(needle, pos)) >= 0:
            offset = pos
            pos += 1
            if offset % 4:
                continue
            try:
                _, end = unity_string(raw, offset)
                _, end = unity_string(raw, end)  # editor context / notes
                kind, count = struct.unpack_from("<ii", raw, end)
                if kind != expected_kind or count != 11:
                    continue
                end += 8
                values = []
                for _ in range(count):
                    text, end = unity_string(raw, end)
                    values.append(text)
                if values[0] != russian:
                    continue
                candidates.append((offset, {code: values[index-1] for index, code in codes.items()}))
            except (ValueError, struct.error, UnicodeError):
                continue
        if not candidates:
            return None
        if any(values != candidates[0][1] for _, values in candidates):
            raise ValueError(f"Ambiguous SpeechManager translation for {english!r}")
        return candidates[0]

    def upgrade(path, leaf, kind):
        if kind == 9 and re.search(r"[\u0400-\u052f]", leaf["en"]):
            # One shipped goal copies RU into every language. Recover only from
            # another goal with the identical RU text and a verified bilingual
            # SpeechManager record, never by translating or editing the words.
            candidates = [(key, row) for key, row in table.doc["goals"].items()
                          if row["ru"] == leaf["ru"] and not re.search(r"[\u0400-\u052f]", row["en"])
                          and translations(row["en"], row["ru"], kind)]
            if len({row["en"] for _, row in candidates}) != 1:
                raise ValueError(f"No unique source-backed alias for corrupt goal {path}")
            key, row = candidates[0]
            for code in ("en", "de", "es", "pt-br", "zh-cn"):
                leaf.pop(code, None)
            leaf["en"] = row["en"]
            table.source.setdefault("goal_aliases", {})[path] = "/goals/" + key
        found = translations(leaf["en"], leaf["ru"], kind)
        if found is None:
            print("No bilingual SpeechManager anchor:", path)
            return
        offset, values = found
        leaf["_i18n"] = 1
        table.add(path, leaf, "en", leaf["en"], resource, f"SpeechManager/path_id:{pid}/english_offset:{offset}/language:en")
        for code, text in values.items():
            table.add(path, leaf, code, text, resource, f"SpeechManager/path_id:{pid}/english_offset:{offset}/language:{code}")

    for section in ("episodes", "goals", "items"):
        for key, leaf in table.doc[section].items():
            upgrade(f"/{section}/{esc(key)}", leaf, {"episodes": 5, "goals": 9, "items": 3}[section])
    for index, row in enumerate(table.doc["achievements"]):
        for field, enfield in (("ru", "en"), ("ru_desc", "en_desc")):
            leaf = row[field] if isinstance(row[field], dict) else {"ru": row[field], "en": row[enfield]}
            upgrade(f"/achievements/{index}/{field}", leaf, 5)
            if leaf.get("_i18n"):
                row[field] = leaf
    table.finish(write)


def silent_hill_2(root, write):
    table = Table("silent_hill_2/card_names")
    relative = "SHProto/Content/Paks/SHProto-Windows.pak"
    pak = Pak(root / relative)
    digest = file_sha256(root / relative)
    anchors = [(dest.rsplit("/", 1)[0], source["key"]) for dest, source in
               table.source["i18n"].items() if dest.endswith("/en")]
    en_member = "SHProto/Content/Localization/Game/en/Game.locres"
    en_data = pak.read(en_member)
    en_strings = locres(en_data)
    en_resource = table.resource(file=relative, sha256=digest, member=en_member, resource_sha256=sha256(en_data))
    for code, folder in (("de", "de"), ("es", "es-ES"), ("pt-br", "pt-BR"), ("zh-cn", "zh-Hans")):
        member = f"SHProto/Content/Localization/Game/{folder}/Game.locres"
        data = pak.read(member)
        strings = locres(data)
        resource = table.resource(file=relative, sha256=digest, member=member, resource_sha256=sha256(data))
        for dest, key in anchors:
            if isinstance(key, list):
                # Preserve each source string verbatim in JSON. The reader joins
                # building and save-point names for display, as EN/RU already do.
                name = dest.removeprefix("/places/")
                parts = table.doc.setdefault("place_parts", {}).setdefault(name, [{"_i18n": 1} for _ in key])
                for i, part_key in enumerate(key):
                    path = f"/place_parts/{esc(name)}/{i}"
                    table.add(path, parts[i], "en", en_strings[part_key], en_resource, part_key)
                    if part_key in strings:
                        table.add(path, parts[i], code, strings[part_key], resource, part_key)
            elif key in strings:
                table.add(dest, pointer(table.doc, dest), code, strings[key], resource, key)
    table.finish(write)


def insomniac_strings(data):
    sections = dat1_sections(data)
    keys, values = sections[0x4D73CEBD], sections[0x70A382B8]
    offsets = zip(struct.iter_unpack("<I", sections[0xA4EA55B2]),
                  struct.iter_unpack("<I", sections[0xF80DEEB4]))
    return {keys[k:keys.index(0, k)].decode("utf-8"): values[v:values.index(0, v)].decode("utf-8")
            for (k,), (v,) in offsets}


def spider_man_2(root, write):
    toc_path = root / "toc"
    toc = dat1_sections(toc_path.read_bytes()[8:])
    ids = struct.unpack("<" + "Q" * (len(toc[0x506D7B8A])//8), toc[0x506D7B8A])
    spans = list(struct.iter_unpack("<II", toc[0xEDE8ADA9]))
    archive = Dsar(root / "d/localization")
    digest, toc_digest = file_sha256(root / "d/localization"), file_sha256(toc_path)
    assets = {}
    for index, asset in enumerate(ids):
        if asset != 0xBE55D94F171BF8DE:
            continue
        size, archive_index, offset, _ = struct.unpack_from("<IIII", toc[0x65BCF461], index*16)
        if archive_index != 170:
            continue
        span = next(i for i, (start, count) in enumerate(spans) if start <= index < start+count)
        assets[span//8] = (offset, size)
    # DE/ES/BR IDs are cross-checked against the archive table's locale bytes.
    for locale, suffix in ((7, "de"), (15, "es"), (17, "br")):
        rows = [toc[0x398ABFF0][i:i+66] for i in range(0, len(toc[0x398ABFF0]), 66)]
        assert any(row[:64].split(b"\0")[0] == f"d\\soundbank.{suffix}".encode() and row[65] == locale for row in rows)
    tables = [Table("spider_man_2/" + name) for name in ("card_meta", "card_missions", "card_districts")]
    for code, locale in (("de", 7), ("es", 15), ("pt-br", 17), ("zh-cn", 21)):
        offset, size = assets[locale]
        data = archive.read(offset, size)
        strings = insomniac_strings(data)
        for table in tables:
            resource = table.resource(file="d/localization", sha256=digest, toc_file="toc", toc_sha256=toc_digest,
                                      asset_id="0xbe55d94f171bf8de", locale=locale, offset=offset, size=size,
                                      resource_sha256=sha256(data))
            anchors = [(dest.rsplit("/", 1)[0], source["key"]) for dest, source in
                       table.source["i18n"].items() if dest.endswith("/en")]
            for dest, key in anchors:
                if key in strings:
                    table.add(dest, pointer(table.doc, dest), code, strings[key], resource, key)
    for table in tables:
        table.finish(write)




def _i2_rstr(blob, pos):
    n = struct.unpack_from("<i", blob, pos)[0]
    if not 0 <= n <= 1024 * 1024 or pos + 4 + n > len(blob):
        raise ValueError("Invalid I2 string")
    return blob[pos + 4 : pos + 4 + n].decode("utf-8"), (pos + 4 + n + 3) & ~3


def _i2_terms(raw):
    langs_at = raw.rfind(b"\x07\x00\x00\x00English\x00")
    if langs_at < 4:
        raise ValueError("I2 English language header not found")
    n_lang = struct.unpack_from("<i", raw, langs_at - 4)[0]
    pos = langs_at
    names = []
    for _ in range(n_lang):
        name, pos = _i2_rstr(raw, pos)
        code, pos = _i2_rstr(raw, pos)
        pos += 4
        names.append((name, code))
    terms = {}
    scan = 0
    needle = struct.pack("<i", n_lang)
    while True:
        scan = raw.find(needle, scan + 1)
        if scan < 0 or scan > langs_at:
            break
        try:
            q = scan - 4
            term = None
            for back in range(8, 400, 4):
                length = struct.unpack_from("<i", raw, q - back)[0]
                if 0 < length <= back - 4 and back - 4 - length < 4:
                    term = raw[q - back + 4 : q - back + 4 + length].decode("utf-8")
                    break
            if term is None:
                continue
            vals = []
            cur = scan + 4
            for _ in range(n_lang):
                val, cur = _i2_rstr(raw, cur)
                vals.append(val)
        except (ValueError, UnicodeDecodeError, struct.error):
            continue
        if term.isprintable() and "/" in term:
            terms[term] = vals
    return names, terms


def nine_sols(root, write):
    table = Table("nine_sols")
    extracted_bin = root / "lang_LanguageSourceAsset_74063.bin"
    if extracted_bin.is_file():
        raw = extracted_bin.read_bytes()
        pid = 74063
        data_sha = table.source["resources"]["cf81b094a275624e"]["sha256"]
    else:
        import UnityPy
        unity_path = root / "NineSols_Data/data.unity3d"
        if not unity_path.is_file():
            unity_path = root / "data.unity3d"
        data_sha = file_sha256(unity_path)
        env = UnityPy.load(str(unity_path))
        raw = None
        pid = None
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                d = obj.read(check_read=False)
                cls = d.m_Script.read().m_ClassName if d.m_Script else ""
            except Exception:
                continue
            if cls == "LanguageSourceAsset":
                raw = obj.get_raw_data()
                pid = obj.path_id
                break
        if raw is None:
            raise ValueError("LanguageSourceAsset not found")
    names, terms = _i2_terms(raw)
    lang_idx = {code: idx for idx, (_, code) in enumerate(names) if code}
    resource = table.resource(
        file="data.unity3d",
        sha256=data_sha,
        path_id=pid,
        mono_behaviour="LanguageSourceAsset",
        resource_sha256=sha256(raw),
    )
    anchors = [(dest.rsplit("/", 1)[0], src["key"]) for dest, src in list(table.source["i18n"].items()) if dest.endswith("/en")]
    for dest, key in anchors:
        m = re.search(r"/term:(.+)/language:en-US$", key)
        if not m:
            continue
        term = m.group(1)
        if term not in terms:
            continue
        row = terms[term]
        leaf = pointer(table.doc, dest)
        for code, src_code in (("de", "de-DE"), ("es", "es-ES"), ("pt-br", "pt-BR"), ("zh-cn", "zh-CN")):
            idx = lang_idx.get(src_code)
            if idx is not None and row[idx]:
                table.add(dest, leaf, code, row[idx], resource, f"LanguageSourceAsset/path_id:{pid}/term:{term}/language:{src_code}")
    table.finish(write)


def life_is_strange_double_exposure(root, write):
    table = Table("life_is_strange_double_exposure")
    rows_file = root / "global_localization_rows.json"
    schema_file = root / "native_schema.json"
    if not rows_file.is_file() or not schema_file.is_file():
        raise ValueError("Expected extracted codex directory with global_localization_rows.json and native_schema.json")
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    fields = [entry["name"] for entry in schema["schemas"][0]["fields"]]
    rows = json.loads(rows_file.read_text(encoding="utf-8"))
    ucas_sha = table.source["resources"]["7a9bc506485ea5ae"]["sha256"]
    assets_dir = root / "assets"
    asset_resources = {}
    for asset_path in sorted(assets_dir.glob("*Global_Localization.uasset")):
        raw = asset_path.read_bytes()
        asset_resources[asset_path.name] = table.resource(
            file="pakchunk0-Windows.ucas",
            sha256=ucas_sha,
            member=f"Chronos/Content/Data/Localization/Global/{asset_path.name}",
            resource_sha256=sha256(raw),
        )
    col_map = (
        ("de", "GermanText"),
        ("es", "SpanishText"),
        ("pt-br", "BrazilPortugueseText"),
        ("zh-cn", "SimplifiedChineseText"),
    )
    anchors = [(dest.rsplit("/", 1)[0], src["key"]) for dest, src in list(table.source["i18n"].items()) if dest.endswith("/en")]
    for dest, key in anchors:
        parts = key.split("/")
        if len(parts) < 3 or parts[-1] != "EnglishText":
            continue
        row_key = parts[-2]
        asset_name = parts[-3]
        if row_key not in rows or asset_name not in asset_resources:
            continue
        vals = rows[row_key]
        field_vals = {fields[i]: vals[i] for i in range(min(len(fields), len(vals)))}
        leaf = pointer(table.doc, dest)
        res_id = asset_resources[asset_name]
        prefix = "/".join(parts[:-1])
        for code, col_name in col_map:
            text = field_vals.get(col_name, "")
            if text:
                table.add(dest, leaf, code, text, res_id, f"{prefix}/{col_name}")
    table.finish(write)


def life_is_strange_2(root, write):
    paks_dir = root / "paks" if (root / "paks").is_dir() else root
    unpacked_dir = root / "unpacked_loc" if (root / "unpacked_loc").is_dir() else root
    pak_sha_cache = {}
    locres_cache = {}

    def get_locres(pak_name, member):
        cache_key = (pak_name, member)
        if cache_key not in locres_cache:
            if pak_name not in pak_sha_cache:
                p_path = paks_dir / pak_name
                with p_path.open("rb") as pf:
                    pf.seek(-45, 2)
                    tail = pf.read(45)
                if tail[0] != 0 or struct.unpack_from("<I", tail, 1)[0] != 0x5A6F12E1:
                    raise ValueError(f"Unsupported or encrypted PAK v4 footer: {pak_name}")
                pak_sha_cache[pak_name] = file_sha256(p_path)
            l_path = unpacked_dir / member
            data = l_path.read_bytes()
            locres_cache[cache_key] = (locres(data), pak_sha_cache[pak_name], sha256(data))
        return locres_cache[cache_key]

    for tname in ("life_is_strange_2/episodes", "life_is_strange_2/chapters"):
        table = Table(tname)
        old_res = dict(table.source["resources"])
        anchors = [(dest.rsplit("/", 1)[0], src["resource"], src["key"]) for dest, src in list(table.source["i18n"].items()) if dest.endswith("/en")]
        for dest, en_res_id, key in anchors:
            en_res = old_res[en_res_id]
            pak_name = en_res["file"]
            en_member = en_res["member"]
            leaf = pointer(table.doc, dest)
            for code, folder in (("de", "de-DE"), ("es", "es-ES"), ("pt-br", "pt-BR"), ("zh-cn", "zh-CN")):
                member = en_member.replace("/en/", f"/{folder}/")
                strings, pak_sha, data_sha = get_locres(pak_name, member)
                if key in strings and strings[key]:
                    res_id = table.resource(file=pak_name, sha256=pak_sha, member=member, resource_sha256=data_sha)
                    table.add(dest, leaf, code, strings[key], res_id, key)
        table.finish(write)


def _read_remedy_string_tables(game_root: Path, code: str) -> tuple[dict[str, str], list[dict]]:
    """Read Remedy RMDP v2 (.bin + .rmdp) locale/<code >/string_table.bin strictly read-only."""
    merged: dict[str, str] = {}
    records: list[dict] = []
    base = game_root / ("data" if code == "en" else f"localization/{code}")
    for num in ("000", "002", "003"):
        bin_p = base / f"ep999-{num}-{code}.bin"
        rmdp_p = base / f"ep999-{num}-{code}.rmdp"
        if not bin_p.is_file() or not rmdp_p.is_file():
            continue
        raw_bin = bin_p.read_bytes()
        endian = ">" if raw_bin[0] == 1 else "<"
        ver, num_folders, num_files = struct.unpack_from(endian + "III", raw_bin, 1)
        if ver != 2:
            raise ValueError(f"Unsupported Remedy package version {ver}: {bin_p.name}")
        name_size = struct.unpack_from(">I", raw_bin, 13)[0]
        pos = 17 + 8 + 120
        name_base = len(raw_bin) - name_size

        def _name(off: int) -> str:
            if off in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                return ""
            end = raw_bin.find(b"\x00", name_base + off)
            return raw_bin[name_base + off : end].decode("latin1", errors="replace")

        folder_names, prev_ids = [], []
        for _ in range(num_folders):
            _crc, _nn, prev_id, _pad, name_off, _nl, _nf = struct.unpack_from(endian + "IIIIIII", raw_bin, pos)
            pos += 28
            folder_names.append(_name(name_off))
            prev_ids.append(prev_id)
        folders = []
        for i in range(num_folders):
            nm, pid = folder_names[i], prev_ids[i]
            while pid not in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                if folder_names[pid]:
                    nm = folder_names[pid] + "/" + nm
                pid = prev_ids[pid]
            folders.append(nm)

        bin_sha = file_sha256(bin_p)
        rmdp_sha = file_sha256(rmdp_p)
        with rmdp_p.open("rb") as rf:
            for _ in range(num_files):
                _nc, _nf, prev_id, _fl, name_off, offset, size, _dc = struct.unpack_from(endian + "IIIIIQQI", raw_bin, pos)
                pos += 40
                nm = _name(name_off)
                folder = folders[prev_id] if prev_id < len(folders) else ""
                full_name = f"{folder}/{nm}" if folder else nm
                if "string_table.bin" not in full_name:
                    continue
                rf.seek(offset)
                st_bytes = rf.read(size)
                spos = 4
                count = struct.unpack_from("<I", st_bytes, 0)[0]
                for _ in range(count):
                    klen = struct.unpack_from("<I", st_bytes, spos)[0]
                    spos += 4
                    key = st_bytes[spos : spos + klen].decode("ascii", errors="replace")
                    spos += klen
                    vlen = struct.unpack_from("<I", st_bytes, spos)[0]
                    spos += 4
                    val = st_bytes[spos : spos + vlen * 2].decode("utf-16-le", errors="replace")
                    spos += vlen * 2
                    merged[key] = val
                records.append(
                    {
                        "file": rmdp_p.relative_to(game_root).as_posix(),
                        "sha256": rmdp_sha,
                        "index_file": bin_p.relative_to(game_root).as_posix(),
                        "index_sha256": bin_sha,
                        "member": full_name,
                        "resource_sha256": sha256(st_bytes),
                    }
                )
    return merged, records


def alan_wake(root, write):
    loc_by_code = {}
    res_meta = {}
    for code in ("de", "es"):
        strings, recs = _read_remedy_string_tables(root, code)
        if not strings or not recs:
            raise ValueError(f"Missing Alan Wake {code} string_table.bin under {root}")
        loc_by_code[code] = strings
        res_meta[code] = recs[-1]

    # 1. episodes.json (episodes[] + levels{})
    ep_table = Table("alan_wake/episodes")
    ep_res = {code: ep_table.resource(**meta) for code, meta in res_meta.items()}
    ep_data = ep_table.doc["data"]
    for idx, ep in enumerate(ep_data["episodes"]):
        ep_key = ep["key"]
        for code, strings in loc_by_code.items():
            if ep_key in strings:
                ep_table.add(f"/data/episodes/{idx}", ep, code, strings[ep_key], ep_res[code], ep_key)
        for lidx, lvl in enumerate(ep.get("levels") or []):
            lkey = lvl["key"]
            for code, strings in loc_by_code.items():
                if lkey in strings:
                    ep_table.add(f"/data/episodes/{idx}/levels/{lidx}", lvl, code, strings[lkey], ep_res[code], lkey)
    for lid, info in ep_data["levels"].items():
        ekey, lkey = info["episode_key"], info["level_key"]
        for code, strings in loc_by_code.items():
            if ekey in strings:
                ep_table.add(f"/data/levels/{esc(lid)}", info, f"episode_{code}", strings[ekey], ep_res[code], ekey)
            if lkey in strings:
                ep_table.add(f"/data/levels/{esc(lid)}", info, f"level_{code}", strings[lkey], ep_res[code], lkey)
    ep_table.finish(write)

    # 2. collectibles.json (strip trailing ':' to match existing en/ru format)
    col_table = Table("alan_wake/collectibles")
    col_res = {code: col_table.resource(**meta) for code, meta in res_meta.items()}
    for item_id, item in col_table.doc["data"]["items"].items():
        ckey = item["key"]
        for code, strings in loc_by_code.items():
            if ckey in strings:
                clean = strings[ckey].rstrip(":： ").strip()
                col_table.add(f"/data/items/{esc(item_id)}", item, code, clean, col_res[code], ckey)
    col_table.finish(write)


# Counter of the card -> (string of the game, the words taken from it). None: the whole string.
# A string such as "Berserker Souls defeated: %d of %d" gives only its noun, and the extraction stops
# if a new version of the game says it in other words.
GOD_OF_WAR_NAMES = {
    "odin_ravens": (47524, None),        # Odin's Ravens
    "draugr_holes": (16739, None),       # Draugr Holes
    "hel_tears": (64165, None),          # Hel Tears
    "lindwyrms_caught": (8692, None),    # The Lost Lindwyrms
    "stags": (16740, None),              # Seasonal Stags
    "flowers": (43062, None),            # Nine Realms in Bloom
    "nornir": (4958, None),              # Nornir Chests
    "berserkers": (22394, {"en": "Berserker Souls", "ru": "души берсерков", "de": "Berserkerseelen",
                           "es": "Almas berserker", "pt-br": "Almas dos Berserkers", "zh-cn": "狂战士之魂"}),
    "chests": (63238, {"en": "Nornir Chests Opened", "ru": "Открытые сундуки норн", "de": "Geöffnete Nornentruhen",
                       "es": "Cofres de las nornas abiertos", "pt-br": "Baús Nornir abertos", "zh-cn": "已打开诺伦三女神宝箱"}),
    "apples": (43156, {"en": "Apples of Iðunn", "ru": "яблоки Идунн", "de": "Iðunn-Äpfel",
                       "es": "manzanas de Iðunn", "pt-br": "Maçãs de Iðunn", "zh-cn": "伊登的苹果"}),
    "horns": (43156, {"en": "Horns of Blood Mead", "ru": "рога мёда крови", "de": "Hörner mit Blutmet",
                      "es": "cuernos de hidromiel sangrienta", "pt-br": "Frascos de Hidromel Sangrento", "zh-cn": "血蜜酒号角"}),
}
GOD_OF_WAR_LANGUAGES = {"en": "en", "ru": "ru", "de": "de", "es": "es", "pt-br": "bp", "zh-cn": "chs"}


def god_of_war_ragnarok(root, write):
    """The language files are plain LZ4 frames with "*<id>*<line break><text>"."""
    import lz4.frame
    table = Table("god_of_war_ragnarok")
    for code, name in GOD_OF_WAR_LANGUAGES.items():
        relative = f"exec/wad/pc_le/r_lang_{name}.wad"
        text = lz4.frame.decompress((root / relative).read_bytes()).decode("utf-8", errors="ignore")
        strings = {int(number): body.strip() for number, body in re.findall(r"\*(\d+)\*\r?\n(.*?)(?=\*\d+\*|\Z)", text, re.S)}
        resource = table.resource(file=relative, sha256=file_sha256(root / relative))
        for key, (number, words) in GOD_OF_WAR_NAMES.items():
            value = strings[number]
            if words:
                if words[code] not in value:
                    raise ValueError(f"String {number} ({code}) changed: {value!r}")
                value = words[code][0].upper() + words[code][1:]
            table.add(f"/names/{key}", table.doc["names"][key], code, value, resource, str(number))
    table.finish(write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", choices=("inscryption", "sally_face", "silent_hill_2", "spider_man_2", "nine_sols", "life_is_strange_double_exposure", "life_is_strange_2", "alan_wake", "god_of_war_ragnarok"))
    parser.add_argument("--game-root", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    globals()[args.game](args.game_root, args.write)
