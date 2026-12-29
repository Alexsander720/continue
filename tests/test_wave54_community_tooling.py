"""Synthetic save copies and offline catalogue fixtures for the contributor pipeline."""
import gzip
import json
import os
from pathlib import Path
import sqlite3
import stat
import struct
import sys
from types import SimpleNamespace
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugin/py_modules"), str(ROOT / "tools")]
import build_community_catalog as build
import community_catalog as catalog
import community_readers as cr
import inspect_save as inspector
import validate_community_reader as validator


def definition(**override):
    return {"version": 1, "root": "documents", "format": "json", "path": "Example/save.dat",
            "name": "Example Quest", "author": "Tester",
            "facts": [{"id": "gold", "label": "Gold", "path": "gold"}], **override}


def write(path, data):
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
    return path


def document(readers=None, **override):
    return json.dumps({"version": 1, "updated": "2026-12-24",
                       "readers": {"999999": definition()} if readers is None else readers, **override}).encode()


@pytest.mark.parametrize("bad", [b'{"gold":2,"gold":3}', b'{"gold":0,"x":NaN}', b'{"gold":-Infinity}',
                                 b'{"gold":1e999}', br'{"gold":"\ud800"}', b'[{"gold":12345678}',
                                 b'\xef\xbb\xbf[{"gold":12345678}'])
def test_bad_json_is_not_rescued_as_an_embedded_object(tmp_path, bad):
    with pytest.raises(ValueError):
        cr._card(definition(), bad, None, 0)
    with pytest.raises(ValueError):
        inspector.extract_fields(write(tmp_path / "a.json", bad))


def test_duplicate_definition_and_depth_fail_across_entry_points(tmp_path, capsys):
    data = tmp_path / "data"
    folder = data / "community_readers"
    folder.mkdir(parents=True)
    file = folder / "999999.json"
    for raw in [b'{"root":"appdata",' + json.dumps(definition()).encode()[1:], b"[" * 10000]:
        file.write_bytes(raw)
        assert not cr.has_reader(999999, data)
        assert not cr.import_reader_from_downloads(data, 999999, search_dirs=[folder])["ok"]
        with pytest.raises(ValueError, match="999999.json"):
            build.collect(folder)
        assert validator.main([str(file)]) == 1
        assert not json.loads(capsys.readouterr().err)["schema_ok"]
        assert file.read_bytes() == raw


@pytest.mark.parametrize("compress", [gzip.compress, zlib.compress])
def test_compression_limit_and_integrity(compress, monkeypatch):
    raw = compress(b"level=" + b"1" * 300)
    assert len(raw) < 100
    for payload in (raw[:-1], raw + b"trailer"):
        with pytest.raises(ValueError):
            cr._decompress_bounded(payload, 512)
    monkeypatch.setattr(cr, "MAX_REGEX_TEXT", 100)
    with pytest.raises(ValueError, match="too large"):
        cr._card(definition(format="regex"), raw, None, 0)


@pytest.mark.parametrize("fmt, content, path", [
    ("json", '{"gold":%d,"place":"Ліс"}', "gold"),
    ("ini", 'gold = "%d"\rplace = Ліс\r', "root.gold"),
    ("xml", '<save><gold>%d</gold><place>Ліс</place></save>', "save/gold"),
])
def test_compressed_unicode_read_only_stages(tmp_path, fmt, content, path):
    files = []
    for value, encoding, wrap in [(1, "utf-8-sig", gzip.compress), (2, "utf-16", zlib.compress),
                                   (3, "utf-32", bytes)]:
        file = write(tmp_path / f"{value}.sav", wrap((content % value).encode(encoding)))
        files.append(file)
    original = [file.read_bytes() for file in files]
    try:
        for file in files:
            file.chmod(stat.S_IREAD)
        result = inspector.diff_stages(files)
        assert result["format"] == fmt and result["changes"][0]["values"] == [1, 2, 3]
        assert "Ліс" in result.before.values()
        draft = inspector.build_community_reader_spec(result, include=[path])
        spec = write(tmp_path / "999999.json", draft)
        for index, file in enumerate(files, 1):
            report = validator.validate_definition(spec, save_sample=file)
            assert report["card"]["facts"][0]["value"] == str(index)
        assert [file.read_bytes() for file in files] == original
    finally:
        for file in files:
            file.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize("payload", [b"[s]\nx=\xff", b"[s]\nx=\0", b"[s]\nx=" + b"y" * 4096,
                                     b"[s]\n" + b"\n" * 65536], ids=["utf8", "nul", "long", "many"])
def test_ini_bounds_and_invalid_encoding(payload):
    with pytest.raises(ValueError):
        cr._ini(payload)
    with pytest.raises(ValueError, match="Invalid INI"):
        inspector._flatten_ini(payload)


def test_text_identifiers_and_json_arrays():
    assert inspector._flatten_ini(b'code="0012"\n') == {"root.code": "0012"}
    assert inspector._flatten_xml(b'<save><id>007</id></save>') == {"save/id": "007"}
    assert inspector.detect_format(Path("file.sav"), b'[1,2]\r\n') == "json"
    assert inspector.detect_format(Path("file.sav"), b'[{"name":"x"}]\n') == "json"
    assert inspector.detect_format(Path("file.sav"), b'["x=y"]\n') == "json"
    assert inspector.detect_format(Path("file.sav"), b'[s]\r\nx: 7') == "ini"
    assert inspector._flatten_ini(b"[DEFAULT]\na=1\n[b]\nc=3\n[d]\n") == {"DEFAULT.a": 1, "b.c": 3}


@pytest.mark.parametrize("payload", [b"<s>" + b"<a/>" * 65536 + b"</s>", b"<" + b"x" * 1025 + b"/>",
                                     b'<?xml version="1.0" encoding="unknown"?><s>\xff</s>'],
                         ids=["nodes", "name", "codec"])
def test_xml_limits_and_unknown_codec(payload):
    with pytest.raises(ValueError):
        cr._xml(payload)


@pytest.mark.parametrize("declared, codec, value", [
    ("latin-1", "latin-1", "Ã©"),  # C3 A9 is also valid UTF-8, with a different meaning
    ("ISO-8859-1", "latin-1", "café"), ("windows-1252", "cp1252", "€"),
    ("cp1252", "cp1252", "Ã©"), ("US-ASCII", "ascii", "camp"),
    ("UTF-8", "utf-8-sig", "Ліс"), ("UTF-16", "utf-16", "雪"),
    ("UTF-16BE", "utf-16-be", "雪"), ("utf-32", "utf-32", "雪"),
])
def test_xml_uses_declared_encoding(declared, codec, value):
    raw = f"<?xml version='1.0'\n encoding = '{declared}'?><s>{value}</s>".encode(codec)
    assert cr._xml(raw) == inspector._flatten_xml(raw) == {"s": value}


@pytest.mark.parametrize("declared, codec, value", [
    ("bogus", "utf-8", "plain"), ("bogus", "utf-16", "plain"),
    ("latin-1", "utf-8-sig", "plain"), ("UTF-8", "utf-16", "plain"),
    ("UTF-16BE", "utf-16-le", "plain"), ("UTF-16", "utf-8", "plain"),
    ("ascii", "utf-8", "café"), ("utf-8", "latin-1", "café"),
    ("unicode_escape", "ascii", "plain"),
])
def test_xml_rejects_unknown_incompatible_and_invalid_encodings(declared, codec, value):
    raw = f'<?xml version="1.0" encoding="{declared}"?><s>{value}</s>'.encode(codec)
    with pytest.raises(ValueError):
        cr._xml(raw)
    with pytest.raises(ValueError, match="Invalid XML"):
        inspector._flatten_xml(raw)


@pytest.mark.parametrize("first, second", [
    (b"\xa1x", b"\xa1x"), (b"\xa1x", b"\xd9\x01x"), (b"\x01", b"\xcd\x00\x01"),
    (b"\xff", b"\xd0\xff"), (b"\xc4\x01x", b"\xc5\x00\x01x"),
])
def test_messagepack_rejects_duplicate_decoded_keys_per_map(first, second):
    with pytest.raises(ValueError, match="duplicate"):
        cr._msgpack(b"\x91\x82" + first + b"\x01" + second + b"\x02")
    assert len(cr._msgpack(b"\x92\x81" + first + b"\x01\x81" + second + b"\x02")) == 2


def test_messagepack_scalar_types_and_selectors():
    # {"a.b": [false, -2, {"n": 3}], 5: 8, "x": 2.5, "e": ext, "b": binary}
    data = (b"\x85\xa3a.b\x93\xc2\xfe\x81\xa1n\x03\x05\x08\xa1x\xca" + struct.pack(">f", 2.5)
            + b"\xa1e\xd4\x00\x01\xa1b\xc4\x01\xff")
    paths = ["a.b.0", "a.b.-2", "a.b.-1.n", "5", "x", "e", "b", "a.b.-4"]
    spec = definition(format="msgpack", facts=[
        {"id": f"v{i}", "label": "Value", "path": p} for i, p in enumerate(paths)])
    cr._schema(spec)
    assert [f["value"] for f in cr._card(spec, data, None, 0)["facts"]] == ["False", "-2", "3", "8", "2.5"]
    assert cr._count([True, 1, 1.0, False], {"is": 1}) == 2
    assert cr._count([True, 1, 1.0, False], {"is": True}) == 1


@pytest.mark.parametrize("payload", [
    b"\x81\xa1x\x01\x00", b"\x91\xcb" + struct.pack(">d", float("nan")), b"\x91\xca\x11",
    b"\x81\xc3\x01", b"\x81\x91\x01\x01", b"\x91" * 65 + b"\x00", b"\x91\xa1\xff",
    b"\x91\xdf\xff\xff\xff\xff", b"\x91\xc7\x10\x00", b"\x91\xc1", b"\x90\x90", b"\x01",
])
def test_corrupt_or_ambiguous_messagepack(payload):
    with pytest.raises(ValueError):
        cr._msgpack(payload)


def test_msgpack_aggregate_budget(monkeypatch):
    monkeypatch.setattr(cr, "MAX_JSON_NODES", 5)
    assert cr._msgpack(b"\x92\x91\x00\x91\x01") == [[0], [1]]
    with pytest.raises(ValueError, match="limit"):
        cr._msgpack(b"\x92\x92\x00\x01\x91\x01")


def _gvas(value):
    def string(text):
        return struct.pack("<i", len(text) + 1) + text + b"\0"

    return (b"GVAS" + struct.pack("<iiHHHi", 2, 522, 4, 27, 2, 0) + string(b"UE4")
            + struct.pack("<ii", 3, 0) + string(b"Test") + string(b"gold_0") + string(b"IntProperty")
            + struct.pack("<iiBi", 4, 0, 0, value) + string(b"None"))


def test_gvas_stages_and_truncation(tmp_path):
    saves = [write(tmp_path / f"{i}.sav", _gvas(i)) for i in (-3, -1, 0, 7)]
    assert inspector.diff_stages(saves)["changes"][0]["values"] == [-3, -1, 0, 7]
    assert cr._card(definition(format="gvas"), _gvas(-3), None, 0)["facts"][0]["value"] == "-3"
    with pytest.raises(ValueError):
        cr._card(definition(format="gvas"), _gvas(-3)[:-11], None, 0)


def test_sqlite_snapshot_includes_wal_without_writing_to_source(tmp_path, monkeypatch):
    spec = write(tmp_path / "999999.json", definition(format="sqlite", place={"path": "player.level"}, facts=[]))
    db = tmp_path / "copy #1.db"
    con = sqlite3.connect(db)
    try:
        assert con.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        con.execute("CREATE TABLE player(level INTEGER)")
        con.execute("INSERT INTO player VALUES (42)")
        con.execute("CREATE VIEW summary AS SELECT 99 AS level")
        con.commit()
        # Test on a main file + WAL with no SHM file. Opening this directly
        # through SQLite would create one, even with a read-only connection.
        copy = write(tmp_path / "isolated.db", db.read_bytes())
        write(tmp_path / "isolated.db-wal", Path(str(db) + "-wal").read_bytes())
        def snapshot():
            return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.glob("isolated*")}
        before = snapshot()
        connect = sqlite3.connect
        opened = []
        def observe(uri, /, **kwargs):
            assert kwargs["uri"] and "mode=ro" in uri and "isolated" not in uri
            opened.append(uri)
            return connect(uri, **kwargs)
        monkeypatch.setattr(sqlite3, "connect", observe)
        assert inspector.extract_fields(copy) == ("sqlite", {"player[0].level": 42})
        assert validator.validate_definition(spec, save_sample=copy)["card"]["place"] == "42"
        assert cr._read_sqlite_fields(copy.read_bytes(), ["player.level", "summary.level", "player.bad"], copy) == {
            "player.level": 42}
        assert cr._read_sqlite_fields(copy.read_bytes(), ["player.level"]) == {}
        assert "immutable=1" in opened[-1] and "immutable" not in opened[0]
        assert snapshot() == before
    finally:
        con.close()


def test_sqlite_hot_journal_rolls_back_only_in_private_copy(tmp_path):
    writer = tmp_path / "writer.db"
    frozen = tmp_path / "frozen.db"
    con = sqlite3.connect(writer)
    try:
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("PRAGMA page_size=4096")
        con.execute("PRAGMA cache_size=3")
        con.execute("CREATE TABLE player(level INTEGER, pad BLOB)")
        con.executemany("INSERT INTO player VALUES (?, zeroblob(3000))", [(42,)] * 32)
        con.commit()
        # Force dirty pages out of the small cache, then freeze the pair
        # before the writer rolls back. Never open the frozen source in SQLite.
        con.execute("UPDATE player SET level=77")
        for suffix in ("", "-journal"):
            write(Path(str(frozen) + suffix), Path(str(writer) + suffix).read_bytes())
    finally:
        con.close()

    def snapshot():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}

    before = snapshot()
    raw = frozen.read_bytes()
    assert cr._read_sqlite_fields(raw, ["player.level"]) == {"player.level": 77}
    with cr._sqlite_snapshot(raw, frozen) as private:
        assert Path(private.execute("PRAGMA database_list").fetchone()[2]).parent != tmp_path
        assert private.execute("PRAGMA query_only").fetchone() == (1,)
        assert private.execute("SELECT DISTINCT level FROM player").fetchall() == [(42,)]
    assert snapshot() == before


def test_sqlite_retries_replaced_database_and_discards_old_journal(tmp_path, monkeypatch):
    source, replacement = tmp_path / "save.db", tmp_path / "next.db"
    for path, level in [(source, 1), (replacement, 2)]:
        con = sqlite3.connect(path)
        try:
            con.execute("CREATE TABLE player(level INTEGER)")
            con.execute("INSERT INTO player VALUES (?)", (level,))
            con.commit()
        finally:
            con.close()
    journal = write(tmp_path / "save.db-journal", bytes(512))
    old = source.read_bytes()
    read_file = cr._read_file
    reads = []

    def replace_during_copy(path, limit):
        result = read_file(path, limit)
        reads.append(path)
        if path == journal:
            replacement.replace(source)
            journal.unlink()
        return result

    monkeypatch.setattr(cr, "_read_file", replace_during_copy)
    with cr._sqlite_snapshot(old, source) as private:
        db = Path(private.execute("PRAGMA database_list").fetchone()[2])
        assert not Path(str(db) + "-journal").exists()
        assert private.execute("SELECT level FROM player").fetchone() == (2,)
    assert reads == [source, journal, source]


def test_sqlite_declines_external_super_journal_before_recovery(tmp_path, monkeypatch):
    source = write(tmp_path / "save.db", b"SQLite format 3\0" + bytes(4096))
    write(tmp_path / "save.db-journal", bytes(512) + b"\xd9\xd5\x05\xf9\x20\xa1\x63\xd7")
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("opened multi-database journal"))
    with pytest.raises(ValueError, match="super-journal"):
        cr._read_sqlite_fields(source.read_bytes(), ["player.level"], source)


@pytest.mark.parametrize("field", ["st_mtime_ns", "st_size", "st_ino"])
def test_sqlite_detects_single_metadata_change(tmp_path, monkeypatch, field):
    source = write(tmp_path / "save.db", b"SQLite format 3\0" + bytes(4096))
    read_file = cr._read_file
    reads = []

    def change_once(path, limit):
        result = read_file(path, limit)
        if not reads:
            info = path.stat()
            if field == "st_ino":
                write(tmp_path / "swap.db", result[0]).replace(path)
            elif field == "st_size":
                write(path, result[0] + b"x")
            delta = 2_000_000_000 if field == "st_mtime_ns" else 0
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + delta))
        reads.append(path)
        return result

    monkeypatch.setattr(cr, "_read_file", change_once)
    cr._copy_sqlite(source, tmp_path / "private.db")
    assert reads == [source, source]


@pytest.mark.parametrize("suffix", ["", "-wal", "-journal"])
def test_sqlite_rejects_repeated_changes_before_opening(tmp_path, monkeypatch, suffix):
    source = write(tmp_path / "save.db", b"SQLite format 3\0" + bytes(4096))
    changed = Path(str(source) + suffix)
    read_file = cr._read_file
    attempts = []

    def churn(path, limit):
        result = read_file(path, limit)
        if path == source:
            attempts.append(path)
            with changed.open("ab") as stream:
                stream.write(b"x")
        return result

    monkeypatch.setattr(cr, "_read_file", churn)
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("opened unstable copy"))
    with pytest.raises(ValueError, match="unstable SQLite"):
        cr._read_sqlite_fields(source.read_bytes(), ["player.level"], source)
    assert len(attempts) == 2


def test_sqlite_multi_stage_and_corruption(tmp_path):
    paths = [tmp_path / f"stage{i}.db" for i in range(3)]
    for i, path in enumerate(paths):
        con = sqlite3.connect(path)
        try:
            con.execute("CREATE TABLE player (level INTEGER)")
            con.executemany("INSERT INTO player VALUES (?)", [(i,)] + [(1,)] * 32)
            con.commit()
        finally:
            con.close()
    result = inspector.diff_stages(paths)
    assert result["changes"][0]["values"] == [0, 1, 2]
    assert any("first 32 SQLite rows" in w for w in result["warnings"])
    with pytest.raises(ValueError, match="SQLite"):
        inspector._flatten_sqlite(paths[0].read_bytes()[:100])
    assert len(list(tmp_path.iterdir())) == 3


def test_four_stage_cli_noise_bool_changes_and_selector_roundtrip(tmp_path, capsys):
    paths = []
    for i in range(4):
        paths.append(write(tmp_path / f"sample{i}.json", {
            "sessionUUID": f"id{i}", "lastSaved": i, "screen": {"width": 900 + i},
            "resolution": [600 + i, 800 + i], "musicVolume": i, "utc_timestamp": i,
            "id": f"aaaaaaaa-aaaa-aaaa-aaaa-{i:012d}", "updated": f"2025-10-01T10:00:0{i}Z",
            "where": {"area": "村" + str(i)}, "gold": i - 2, "flag": [True, 1, True, 1][i],
            "transient": i % 3, "slots": [{"player.stats": [{"xp": n}]} for n in range(65 + i)],
        }))
    out = tmp_path / "999999.json"
    last = "slots.-1.player.stats.-1.xp"
    assert inspector.main([*map(str, paths), "--auto-draft", "--include", last, "--out", str(out)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["stage_count"] == 4
    changes = {row["path"]: row for row in result["changes"]}
    assert changes["flag"]["kind"] == "changed"
    assert changes["transient"]["kind"] == "returned_to_start"
    assert changes["gold"]["values"] == [-2, -1, 0, 1]
    assert "sessionUUID" in changes and "musicVolume" in changes
    spec = json.loads(out.read_bytes())
    assert spec["place"]["path"] == "where.area"
    assert [fact["path"] for fact in spec["facts"]] == [last, "gold"]
    for n, path in enumerate(paths):
        report = validator.validate_definition(out, save_sample=path)
        assert report["card"]["facts"][0]["value"] == str(64 + n)
    diff = inspector.diff_stages(paths)
    assert inspector.build_community_reader_spec(diff, include=["musicVolume"])["facts"][0]["path"] == "musicVolume"
    with pytest.raises(ValueError, match="once"):
        inspector.build_community_reader_spec(diff, include=[last, last])
    with pytest.raises(ValueError, match="four"):
        inspector.diff_stages(paths + paths[:1])


@pytest.mark.parametrize("option", ["--include", "--place", "--objective"])
def test_cli_counts_explicit_tail_outside_preview(tmp_path, capsys, option):
    paths = [write(tmp_path / f"{i}.json", {"items": [0] * (65 + i) + [v]})
             for i, v in enumerate([2, 7, 2])]
    out = tmp_path / "draft.json"
    assert inspector.main([*map(str, paths), option, "items.-1", "--out", str(out)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed_count"] == result["changes_shown"] == 1
    assert result["total_fields"] == 65
    assert result["changes"] == [{"path": "items.-1", "before": 2, "after": 2,
                                   "kind": "returned_to_start", "values": [2, 7, 2]}]
    spec = json.loads(out.read_bytes())
    selected = spec["facts"][0] if option == "--include" else spec[option[2:]]
    assert selected["path"] == "items.-1"


def test_cli_counts_visible_tail_alias_once(tmp_path, capsys):
    paths = [write(tmp_path / f"{i}.json", {"items": [i]}) for i in range(2)]
    assert inspector.main([*map(str, paths), "--include", "items.-1", "--out", str(tmp_path / "out")]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed_count"] == result["total_fields"] == 1


def test_auto_draft_noise_uses_whole_words_and_setting_context(tmp_path):
    noise = ["lastSaveTimeUtc", "last_save_time_UTC", "sessionTime", "displayWidth",
             "DisplayHeight", "display_resolution", "musicVolume", "profileTimestampUtc", "sessionGUID"]
    progress = ["volumesCollected", "questResolution", "quest_resolution", "questsCompleted"]
    paths = [write(tmp_path / f"{i}.json", {key: i for key in noise + progress}) for i in range(2)]
    diff = inspector.diff_stages(paths)
    assert diff["changed_count"] == len(noise + progress)
    spec = inspector.build_community_reader_spec(diff, auto_draft=True, max_facts=32)
    assert {f["path"] for f in spec["facts"]} == set(progress)
    assert inspector.build_community_reader_spec(diff, include=noise)["facts"][0]["path"] == noise[0]


def test_dotted_collision_and_alias_identity(tmp_path):
    saves = [write(tmp_path / f"{i}.json", {"p": {"level": i}, "p.level": 99,
                                            "a.b": {"v": i}, "a": {"b": {"v": {}}},
                                            "items": [{"id": i}]}) for i in range(2)]
    diff = inspector.diff_stages(saves)
    assert diff.after == {"p.level": 1, "items.0.id": 1}
    assert any("ambiguous dotted" in w for w in diff["warnings"])
    with pytest.raises(ValueError, match="aliases"):
        inspector.build_community_reader_spec(diff, include=["items.00.id", "items.-1.id"])
    with pytest.raises(ValueError, match="Format mismatch"):
        inspector.diff_stages([*saves, write(tmp_path / "alt.xml", b"<s>2</s>")])


@pytest.mark.parametrize("payload, hint", [
    (b"", "Empty"), (b"PK\x03\x04", "compressed"), (b"\x28\xb5\x2f\xfd", "compressed"),
    (b"\x00\xff\xfe\xff", "opaque"), (b"\x1f\x8b", "gzip"),
])
def test_opaque_and_empty_save_diagnostics(tmp_path, capsys, payload, hint):
    sample = write(tmp_path / "copy.sav", payload)
    draft = tmp_path / "draft.json"
    assert inspector.main([str(sample), str(sample), "--out", str(draft), "--auto-draft"]) == 1
    assert hint in json.loads(capsys.readouterr().err)["error"]
    assert not draft.exists()


def test_all_stage_and_sidecar_aliases_are_reserved(tmp_path, capsys):
    inputs = [write(tmp_path / f"{i}.json", {"gold": i}) for i in range(4)]
    original = [file.read_bytes() for file in inputs]
    for dest in [*inputs, *[Path(str(inputs[2]) + suffix) for suffix in ("-wal", "-shm", "-journal")]]:
        assert inspector.main([*map(str, inputs), "--out", str(dest), "--auto-draft"]) == 1
        assert "separate" in json.loads(capsys.readouterr().err)["error"]
    assert [file.read_bytes() for file in inputs] == original
    assert set(tmp_path.iterdir()) == set(inputs)


@pytest.mark.parametrize("mode, links", [(stat.S_IFLNK, 1), (stat.S_IFIFO, 1), (stat.S_IFREG, 2)])
def test_destination_metadata_blocks_links_and_special_files(tmp_path, monkeypatch, mode, links):
    # Also cover restricted Windows workers where the OS denies link creation.
    dest = tmp_path / "draft.json"
    original = Path.lstat
    def metadata(path):
        if path == dest:
            return SimpleNamespace(st_mode=mode, st_nlink=links, st_file_attributes=0)
        return original(path)
    monkeypatch.setattr(Path, "lstat", metadata)
    with pytest.raises(ValueError):
        inspector._check_destination(dest, [])


def test_draft_parent_link_and_late_alias_leave_previous_file(tmp_path, monkeypatch, capsys):
    saves = [write(tmp_path / f"{n}.sav", {"gold": n}) for n in (1, 2)]
    folder = tmp_path / "drafts"
    folder.mkdir()
    draft = write(folder / "reader.json", b"old")
    original = Path.lstat
    def linked_parent(path):
        if path == folder:
            return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
        return original(path)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "lstat", linked_parent)
        with pytest.raises(ValueError, match="Unsafe"):
            inspector._check_destination(draft, saves)
    samefile = os.path.samefile
    def alias_at_replace(a, b):
        if a == draft and b == saves[1] and list(folder.glob(".reader-draft-*")):
            return True
        return samefile(a, b)
    monkeypatch.setattr(os.path, "samefile", alias_at_replace)
    assert inspector.main([*map(str, saves), "--out", str(draft), "--auto-draft"]) == 1
    assert "separate" in json.loads(capsys.readouterr().err)["error"]
    assert draft.read_bytes() == b"old" and list(folder.iterdir()) == [draft]


@pytest.mark.parametrize("override, hint", [
    ({"path": "Game/NUL .json"}, "relative path"),
    ({"path": "Game/COM¹.sav"}, "relative path"),
    ({"path": "Game/YOUR_STEAM_ID/file"}, "account_dir_wildcard"),
    ({"account_dir_wildcard": True}, "YOUR_STEAM_ID"),
    ({"facts": []}, "at least one fact"),
    ({"place": {"path": "a..b"}}, "place"),
    ({"objective": {"path": "a", "map": {}}}, "objective"),
    ({"facts": [{"id": "v", "label": {"ru": "Ранг"}, "path": "v"}]}, "en"),
    ({"facts": [{"id": "v", "label": "", "path": "v"}]}, "facts[0]"),
    ({"format": "regex", "facts": [], "place": {"pattern": "([z-a])"}}, "regex pattern"),
    ({"format": "regex", "facts": [], "place": {"pattern": "x" * 129}}, "128"),
    ({"format": "regex", "facts": [], "place": {"pattern": "()"}}, "capture"),
])
def test_schema_errors_are_structured_and_specific(tmp_path, capsys, override, hint):
    path = write(tmp_path / "999999.json", definition(**override))
    assert validator.main([str(path)]) == 1
    report = json.loads(capsys.readouterr().err)
    assert not report["schema_ok"] and hint in report["error"]


def test_validator_preview_warnings_limits_and_no_root_mutation(tmp_path, monkeypatch):
    spec = write(tmp_path / "999999.json", definition(
        place={"path": "area", "map": {"1": {"en": "Camp"}}},
        facts=[{"id": "gold", "path": "gold", "label": {"en": "Review label"}}]))
    sample = write(tmp_path / "sample", {"area": 2, "gold": 5})
    monkeypatch.setenv("CONTINUE_LANG", "de")
    result = validator.validate_definition(spec, save_sample=sample, lang="uk")
    assert result["ok"] and result["missing_fields"] == ["place"]
    assert any("missing locales" in w and "uk" in w for w in result["warnings"])
    assert any("map keys" in w and "area" in w for w in result["warnings"])
    assert any("placeholder" in w for w in result["warnings"])
    assert str(tmp_path) not in json.dumps(result)
    assert os.environ["CONTINUE_LANG"] == "de"
    with pytest.raises(ValueError, match="appid"):
        validator.validate_definition(spec, appid_override="not-an-id")
    monkeypatch.setattr(cr, "MAX_SAVE", 1)
    failed = validator.validate_definition(spec, save_sample=sample)
    assert failed["schema_ok"] and not failed["ok"] and any("1 bytes" in w for w in failed["warnings"])
    monkeypatch.setattr(cr, "MAX_SPEC", 10)
    with pytest.raises(ValueError, match="10 bytes"):
        validator.validate_definition(spec)


def test_preview_language_and_count_reference_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    sample = write(tmp_path / "save", {"score": -20000, "runs": [{"complete": False}]})
    spec = write(tmp_path / "999999.json", definition(
        facts=[{"id": "score", "label": {"en": "Score", "de": "Punkte"}, "path": "score"},
               {"id": "done", "label": "Done", "path": "runs", "count": {"field": "completed", "is": True}}]))
    result = validator.validate_definition(spec, save_sample=sample, lang="de")
    assert result["card"]["facts"][0] == {"id": "score", "label": "Punkte", "value": "-20.000"}
    assert result["card"]["facts"][1]["value"] == "0"
    assert any("facts.done.count.field" in w and "completed" in w for w in result["warnings"])
    assert os.environ["CONTINUE_LANG"] == "en"
    write(sample, {"score": 1, "runs": [{"completed": False}]})
    assert not any("count.field" in w for w in validator.validate_definition(spec, save_sample=sample)["warnings"])


def test_explicit_account_path_enables_wildcard(tmp_path):
    saves = [write(tmp_path / f"{n}.json", {"gold": n}) for n in (1, 2)]
    spec = inspector.build_community_reader_spec(inspector.diff_stages(saves), include=["gold"],
                                                 rel_path="Game/YOUR_STEAM_ID/save.json")
    assert spec["account_dir_wildcard"] is True


def test_regex_escaped_open_parenthesis_is_a_capture_atom():
    cr._schema(definition(format="regex", facts=[], place={"pattern": r"(\()"}))
    assert cr._regex(r"(\()", "A(B") == "("
    assert cr._regex(r"^(a\()$", "a(") == "a("
    with pytest.raises(ValueError, match="empty capture"):
        cr._regex(r"\(()", "(")


def test_regex_preview_nonmatch_and_work_budget(tmp_path, monkeypatch):
    spec = write(tmp_path / "999999.json", definition(format="regex", facts=[], place={"pattern": r"gold=(\d+)"}))
    sample = write(tmp_path / "example", b"silver=3")
    preview = validator.validate_definition(spec, save_sample=sample)
    assert not preview["ok"] and any("regex capture" in w for w in preview["warnings"])
    monkeypatch.setattr(cr, "MAX_REGEX_STEPS", 1)
    preview = validator.validate_definition(spec, save_sample=sample)
    assert any("work limit" in w for w in preview["warnings"])
    with pytest.raises(ValueError):
        cr._schema(definition(facts=[{"id": "n", "label": "N", "path": "$", "count": {"is": float("inf")}}]))


@pytest.mark.parametrize("payload", [
    document(extra="unknown"), document(version=True), document(updated=float("nan")),
    b'{"version":1,"version":1,"readers":{}}', b'{"version":1,"readers":{"1":{},"1":{}}}',
])
def test_strict_catalog_envelopes_and_cache(tmp_path, payload):
    with pytest.raises(ValueError):
        catalog.accept(payload)
    write(tmp_path / catalog.FILE, payload)
    assert catalog._load(tmp_path) == {}
    assert catalog.refresh(tmp_path, download=lambda _: (payload, ""))["error"] == "damaged"


def test_catalog_bounds_preserve_previous_copy_and_prevent_silent_truncation(tmp_path, monkeypatch):
    raw = document()
    monkeypatch.setattr(catalog, "MAX_GAMES", 1)
    monkeypatch.setattr(catalog, "MAX_BYTES", len(raw))
    assert catalog.refresh(tmp_path, download=lambda _: (raw, "ok"))["games"] == 1
    with pytest.raises(ValueError):
        catalog.accept(raw + b" ")
    result = catalog.refresh(tmp_path, download=lambda _: (raw + b" ", "new"))
    assert result["error"] == "damaged" and result["games"] == 1
    monkeypatch.setattr(catalog, "MAX_BYTES", 4096)
    too_many = document({"1": definition(), "2": definition(name="Other Quest")})
    with pytest.raises(ValueError, match="too many"):
        catalog.accept(too_many)
    write(tmp_path / catalog.FILE, too_many)
    assert catalog.status(tmp_path)["games"] == 0
    write(tmp_path / catalog.FILE, raw + b" " * 6000)
    assert catalog._load(tmp_path) == {}


def test_cache_revalidates_before_matching_or_network_use(tmp_path):
    readers = {"1": definition(), "2": definition(name="Unsafe", path="../bad"), "3": definition(run="bad")}
    write(tmp_path / catalog.FILE, document(readers, error={"text": "bad"}, failures=True, checked=10**400,
                                           updated="2026-02-31", etag="tag\r\ninvalid"))
    assert catalog.status(tmp_path) == {"games": 1, "checked": None, "updated": None, "error": None}
    assert catalog.match("Unsafe", tmp_path) is None
    assert catalog.entry(2, tmp_path) is None and catalog.match("Example Quest", tmp_path) == 1
    seen = []
    def check(tag):
        seen.append(tag)
        return None, ""
    assert catalog.refresh(tmp_path, download=check)["error"] == "damaged"
    assert not seen[0] and catalog.entry(1, tmp_path) == definition()


def test_catalog_ambiguous_title_is_never_guessed(tmp_path):
    raw = document({"1": definition(), "2": definition(name="Example Quest™")})
    assert catalog.refresh(tmp_path, download=lambda _: (raw, "tag"))["games"] == 2
    assert catalog.match("Example Quest", tmp_path) is None
    assert catalog.entry(2, tmp_path)["name"] == "Example Quest™"


def test_exact_ambiguous_edition_blocks_base_title_fallback(tmp_path):
    readers = {"1": definition(name="Quest"), "2": definition(name="Quest Remastered"),
               "3": definition(name="Quest™ Remastered"), "4": definition(name="QUEST REMASTERED")}
    write(tmp_path / catalog.FILE, document(readers))
    assert catalog.match("Quest Remastered®", tmp_path) is None
    assert catalog.match("Quest", tmp_path) == catalog.match("Quest (GOG)", tmp_path) == 1
    assert catalog.entry(2, tmp_path)["name"] == "Quest Remastered"


@pytest.mark.parametrize("status, length", [(206, 3), (200, 1000), (200, -1)])
def test_incomplete_http_responses_are_refused(monkeypatch, status, length):
    class Response:
        headers = {"Content-Length": str(length)}
        body = document()
        def __enter__(self):
            return self
        def __exit__(self, *exc):
            pass
        def read1(self, n):
            first, self.body = self.body[:n], self.body[n:]
            return first
    response = Response()
    response.status = status
    monkeypatch.setattr(catalog.urllib.request, "build_opener",
                        lambda *args: SimpleNamespace(open=lambda *a, **kw: response))
    with pytest.raises(ValueError):
        catalog._download(None)


def test_storage_and_builder_atomic_failure_preserves_bytes(tmp_path, monkeypatch):
    cache = tmp_path / "data"
    source = tmp_path / "definitions"
    source.mkdir()
    assert catalog.refresh(cache, download=lambda _: (document(), ""))["games"] == 1
    file = write(source / "999999.json", definition())
    target = write(source / build.LIST, b"broken")
    original = (cache / catalog.FILE).read_bytes()
    assert build.main(["--folder", str(source), "--check"]) == 1 and target.read_bytes() == b"broken"
    def fail(*args):
        raise OSError("no room")
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail)
        assert build.main(["--folder", str(source)]) == 1
        assert catalog.refresh(cache, download=lambda _: (document({}), ""))["error"] == "storage"
    assert target.read_bytes() == b"broken"
    assert (cache / catalog.FILE).read_bytes() == original
    assert set(source.iterdir()) == {file, target} and list(cache.iterdir()) == [cache / catalog.FILE]
    assert build.main(["--folder", str(source)]) == 0
    assert build.main(["--folder", str(source), "--check"]) == 0
    with monkeypatch.context() as patch:
        patch.setattr(build, "MAX_BYTES", 100)
        with pytest.raises(ValueError, match="larger"):
            build.collect(source)
    file.write_bytes(file.read_bytes() + b" " * cr.MAX_SPEC)
    with pytest.raises(ValueError, match="oversized"):
        build.collect(source)
