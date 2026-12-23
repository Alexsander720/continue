"""Offline adversarial corpus. All identities, saves and releases are synthetic.

These are bounded regression probes, not a claim of exhaustive fuzzing. No test
discovers the host's saves or downloads a release.
"""
from __future__ import annotations

import ast
import asyncio
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin/py_modules"
sys.path[:0] = [str(ROOT / "pc"), str(MODULES)]

import resume_notes
import save_request_bundle as bundle
import self_update
import steam_local_facts as steam
from ddsaves import _common, cult_of_the_lamb as cotl


# Explicit filenames exercise each reader's selection rules, not just missing files.
READERS = {
    "hades": "Profile1.sav",
    "hades2": "Profile1.sav",
    "balatro": "profile.jkr",
    "ghost_of_tsushima": "auto.sav",
    "dispatch": "SaveSlot0.sav",
    "silent_hill_f": "SaveSlot1.sav",
    "crash_bandicoot": "SAVE_0.sav",
    "dead_cells": "user_0.dat",
    "stardew_valley": "SaveGameInfo",
    "alan_wake": "savegame.aws",
    "cult_of_the_lamb": "meta_0.mp",
    "celeste": "0.celeste",
    "cyberpunk2077": "metadata.9.json",
    "expedition_33": "EXPEDITION_0.sav",
    "god_of_war_ragnarok": "GOWRSAVE0",
    "graveyard_keeper_2": "Steam_1.info",
    "hogwarts_legacy": "HL-00-00.sav",
    "hollow_knight": "user1.dat",
    "horizon_forbidden_west": "slot0.dat",
    "inscryption": "SaveFile.gwsave",
    "it_takes_two": "SaveData.Nuts",
    "life_is_strange_2": "GameSave_Slot1.sav",
    "life_is_strange_double_exposure": "SaveSlot_0_header.sav",
    "little_nightmares": "SaveSlot0_meta.sav",
    "little_nightmares_2": "ProgressionMetaData_0.sav",
    "nier_automata": "SlotData_0.dat",
    "nine_sols": "flags.sav",
    "reanimal": "UserMetaData.sav",
    "sally_face": "SallyFaceGameSave_0.save",
    "silent_hill_2": "SaveGameData_0.sav",
    "slay_the_spire": "IRONCLAD.autosave",
    "spider_man_2": "slot0-s.save",
    "the_last_of_us_part_ii": "SAVEFILE1/params.json",
    "uncharted_lot": "slot.save",
    "undertale": "file0",
    "until_dawn": "SaveGame0.sav",
    "death_stranding_dc": "quicksave0/checkpoint.dat",
    "fran_bow": "FranBow_0.save",
}


def _dir_link(link, target):
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("host does not permit symlinks")
        import _winapi
        _winapi.CreateJunction(str(target), str(link))


def _empty(card):
    assert isinstance(card, dict)
    assert card["facts"] == []
    assert card.get("source_path") is None


def test_corpus_covers_every_shipped_public_reader():
    shipped = {p.stem for p in (MODULES / "ddsaves").glob("*.py")
               if not p.stem.startswith("_") and p.stem != "gvas"}
    assert set(READERS) == shipped


@pytest.mark.parametrize("slug", READERS)
def test_all_readers_seeded_fuzz_no_exception_or_source_changes(tmp_path, slug):
    reader = importlib.import_module("ddsaves." + slug)
    path = tmp_path / READERS[slug]
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2020)
    corpus = [b"", b"\0", b"\xff" * 64, b"GVAS", b"DAT1", b"GGDS",
              b"{}", b"[]", b"null", b"[" * 1400 + b"0" + b"]" * 1400,
              b'{"LastSaveChapter":[],"level_name":[],"atSceneGuid":[]}',
              b"\xdf\xff\xff\xff\xff", b"\x91" * 1400 + b"\xc0"]
    corpus += [rng.randbytes(n) for n in (2, 7, 16, 31, 64, 255, 1024, 4096)]
    for payload in corpus:
        path.write_bytes(payload)
        before = path.stat().st_mtime_ns
        # Direct module entry: a dispatcher catch-all must not hide exceptions.
        assert isinstance(reader.read(path), dict), (slug, payload[:16])
        assert path.read_bytes() == payload
        assert path.stat().st_mtime_ns == before


@pytest.mark.parametrize("slug", READERS)
def test_all_readers_reject_oversize_without_opening_payload(tmp_path, monkeypatch, slug):
    reader = importlib.import_module("ddsaves." + slug)
    path = tmp_path / READERS[slug]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as stream:
        stream.truncate(64 * 1024 * 1024 + 1)
    opened = []
    original_open = Path.open
    def guarded_open(candidate, *args, **kwargs):
        if candidate == path:
            opened.append(str(candidate))
            raise AssertionError("oversized save opened")
        return original_open(candidate, *args, **kwargs)
    monkeypatch.setattr(Path, "open", guarded_open)
    assert reader.read(path)["facts"] == []
    assert not opened


@pytest.mark.parametrize("slug", READERS)
def test_all_readers_refuse_linked_ancestor(tmp_path, monkeypatch, slug):
    real = tmp_path / "real"
    real.mkdir()
    path = real / READERS[slug]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"invalid synthetic save")
    link = tmp_path / "linked"
    _dir_link(link, real)
    opened = []
    original_open = Path.open
    def guarded_open(candidate, *args, **kwargs):
        if candidate.resolve() == path.resolve():
            opened.append(str(candidate))
            raise AssertionError("linked save payload opened")
        return original_open(candidate, *args, **kwargs)
    try:
        reader = importlib.import_module("ddsaves." + slug)
        with monkeypatch.context() as scoped:
            scoped.setattr(Path, "open", guarded_open)
            card = reader.read(link / READERS[slug])
        assert card["facts"] == []
        assert not opened
    finally:
        link.rmdir() if not link.is_symlink() else link.unlink()
    assert path.read_bytes() == b"invalid synthetic save"


@pytest.mark.parametrize("slug", READERS)
def test_all_readers_have_no_write_or_network_effects(tmp_path, slug):
    path = tmp_path / READERS[slug]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"invalid synthetic save")
    # Record violations even if a reader catches the audit hook's exception.
    script = r'''
import importlib, os, sys
sys.path.insert(0, sys.argv[1])
violations = []
def audit(event, args):
    if event.startswith('socket.') or event in ('os.remove', 'os.rename', 'os.mkdir'):
        violations.append(event)
        raise AssertionError(event)
    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
        violations.append('write')
        raise AssertionError('write')
sys.addaudithook(audit)
reader = importlib.import_module('ddsaves.' + sys.argv[2])
assert isinstance(reader.read(sys.argv[3]), dict)
assert not violations, violations
'''
    result = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", script,
                             str(MODULES), slug, str(path)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=25)
    assert result.returncode == 0, result.stderr


def _lz4_frame(size, block):
    # MessagePack [ext(type=98, unpacked sizes), binary LZ4 block].
    sizes = b"\xce" + struct.pack(">I", size)
    return b"\x92\xc7\x05\x62" + sizes + b"\xc6" + struct.pack(">I", len(block)) + block


COTL_BAD = [
    b"E", b"E" + bytes(31), b"E" + bytes(33), b"E" + bytes(48),
    b"E" + bytes(range(32)) + bytes(16),  # aligned AES with invalid padding
    b"\xc0", b"\xc3", b"\xa1x", b"\x90", b"\x91\x01", b"\x80",
    b"\x91" * 1000 + b"\xc0", b"\xdf\xff\xff\xff\xff",
    b"\xdb\xff\xff\xff\xff", b"\x81\x90\x00", b"\x82\x01\x00\x01\x00",
    b"\xc7\xff\x62", b"\xc1", b"\xa1\xff", b"\xc0\xc0",
    _lz4_frame(0, b""), _lz4_frame(0, b"\x10x"), _lz4_frame(0xffffffff, b""),
    _lz4_frame(4, b"\x00\x00\x00"),  # zero offset
    _lz4_frame(5, b"\x10x\x02\x00"),  # back-reference before output
    _lz4_frame(1, b"\xf0"), _lz4_frame(1, b"\x10"),
    b'{"Day":1,"Day":2}', b'{"Day":NaN}',
]


@pytest.mark.parametrize("payload", COTL_BAD, ids=lambda b: b[:12].hex())
def test_cotl_adversarial_layers_return_empty_card(tmp_path, payload):
    path = tmp_path / "meta_0.mp"
    path.write_bytes(payload)
    _empty(cotl.read(path))


@pytest.mark.parametrize("size", [-1, 0, 0xffffffff])
def test_cotl_lz4_size_and_backreference_bounds(size):
    with pytest.raises(ValueError):
        cotl.lz4_block(b"\x00\x00\x00", size)


@pytest.mark.parametrize("length", [0, 1, 15, 17, 31])
def test_cotl_aes_rejects_incomplete_blocks(length):
    with pytest.raises(ValueError):
        cotl.aes_cbc_decrypt(bytes(16), bytes(16), bytes(length))


def test_cotl_valid_schema_positive_control(tmp_path):
    path = tmp_path / "meta_0.mp"
    path.write_bytes(b'{"Day":12,"FollowerCount":3,"PlayTime":3661.5}')
    card = cotl.read(path)
    assert card["progress"] == {"day": 12, "followers": 3, "play_seconds": 3661.5}
    assert len(card["facts"]) == 3


def test_hogwarts_missing_optional_decoder_returns_empty(tmp_path, monkeypatch):
    from ddsaves import hogwarts_legacy
    path = tmp_path / "HL-00-00.sav"
    path.write_bytes(b"invalid synthetic save")
    monkeypatch.setitem(sys.modules, "ooz", None)
    assert hogwarts_legacy.read(path)["facts"] == []


@pytest.fixture
def local_vdf(tmp_path, monkeypatch):
    userdata = tmp_path / "FixturePlayer" / "userdata"
    path = userdata / ("7656119" + "1234567890") / "config/localconfig.vdf"
    path.parent.mkdir(parents=True)
    monkeypatch.setattr(steam, "_steam_userdata_dirs", lambda: [userdata])
    return path


def _vdf():
    return ('"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" {'
            '"123" { "LastPlayed" "1700000000" "Playtime" "42" } } } } } }')


@pytest.mark.parametrize("text", ['"x" {' * 1800, '"unterminated', '}}}{{{',
                                      '"x" "y"', _vdf().replace('"42"', '"NaN"')])
def test_vdf_malformed_and_nested_never_raises(local_vdf, text):
    local_vdf.write_text(text, encoding="utf-8")
    assert isinstance(steam.get_facts(123), dict)
    assert local_vdf.read_text(encoding="utf-8") == text


def test_vdf_seeded_fuzz_stays_offline(local_vdf, monkeypatch):
    import socket
    calls = []
    def forbidden(*args, **kwargs):
        calls.append(True)
        raise AssertionError("network access")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    rng = random.Random(2020)
    for _ in range(50):
        local_vdf.write_bytes(rng.randbytes(rng.randrange(4096)))
        assert isinstance(steam.get_facts(123), dict)
    assert not calls


def test_vdf_oversize_rejected_before_read(local_vdf, monkeypatch):
    with local_vdf.open("wb") as stream:
        stream.truncate(16 * 1024 * 1024 + 1)
    original = Path.read_text
    def guarded(path, *args, **kwargs):
        assert path != local_vdf, "oversized VDF was opened"
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", guarded)
    assert steam.get_facts(123) == {}


def test_symlinked_vdf_is_not_read(local_vdf, tmp_path):
    target = tmp_path / "external.vdf"
    target.write_text(_vdf())
    try:
        local_vdf.symlink_to(target)
    except OSError:
        pytest.skip("host does not permit file symlinks")
    assert steam.get_facts(123) == {}


def test_vdf_returns_only_facts_without_account_identity(local_vdf, caplog):
    local_vdf.write_text(_vdf() + ' "username" "FixturePlayer"')
    facts = steam.get_facts(123)
    assert facts == {"last_played_ts": 1700000000, "playtime_minutes": 42}
    for identity in ("FixturePlayer", local_vdf.parents[1].name):
        assert identity not in json.dumps(facts) + caplog.text


def test_universal_rpc_omits_internal_screenshot_path(local_vdf):
    shots = local_vdf.parents[1] / "760/remote/123/screenshots"
    shots.mkdir(parents=True)
    (shots / "image.jpg").write_bytes(b"synthetic")
    local_vdf.write_text(_vdf())
    assert "screenshot_path" in steam.get_facts(123)  # internal API contains identity
    # Execute the actual RPC method without starting Decky or network services.
    tree = ast.parse((ROOT / "plugin/main.py").read_text(encoding="utf-8"))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
                  and n.name == "get_universal_facts")
    ns = {"asyncio": asyncio, "steam_local_facts": steam, "_appid": int}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "universal_rpc", "exec"), ns)
    async def _settings():
        return {"universal_steam_facts": True, "sfw_mode": False}
    async def _sfw_verified(*a):
        return False
    stub = type("Stub", (), {
        "get_settings": staticmethod(_settings),
        "_adult_game": staticmethod(lambda *a: False),
        "_sfw_hidden": staticmethod(lambda *a: False),
        "_sfw_hidden_verified": staticmethod(_sfw_verified),
        "_shortcut_userdata_dirs": staticmethod(lambda: []),
    })()
    result = asyncio.run(ns["get_universal_facts"](stub, 123))
    assert result["has_screenshot"] is True
    assert "screenshot_path" not in result
    for identity in ("FixturePlayer", local_vdf.parents[1].name, str(shots)):
        assert identity not in json.dumps(result)


@pytest.mark.parametrize("text,expected", [
    ("<script>alert(1)</script>", "<script>alert(1)</script>"),
    ("a\0b\x01\x08\x0b\x0c\x1f\x7fc", "abc"),
    ("x" * 10000, "x" * 240), ("line\n\tend\r", "line\n\tend\r"),
])
def test_notes_sanitize_and_roundtrip_as_text(tmp_path, text, expected):
    path = tmp_path / "notes.json"
    notes = resume_notes.ResumeNotes(str(path))
    assert notes.set("123", text) == expected
    assert notes.get("123") == expected
    assert json.loads(path.read_text(encoding="utf-8")) == {"123": expected}
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("appid", ["../../etc", "../123", "123/../../etc", "1\0", "", "123\n"])
def test_notes_traversal_rejected_without_writes(tmp_path, appid):
    notes = resume_notes.ResumeNotes(str(tmp_path / "notes.json"))
    for operation in (lambda: notes.set(appid, "text"), lambda: notes.get(appid)):
        with pytest.raises(ValueError):
            operation()
    assert list(tmp_path.iterdir()) == []


def test_notes_failed_replace_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "notes.json"
    notes = resume_notes.ResumeNotes(str(path))
    notes.set("123", "previous")
    before = path.read_bytes()
    def fail(*args):
        raise OSError("synthetic rename failure")
    monkeypatch.setattr(resume_notes.os, "replace", fail)
    with pytest.raises(OSError):
        notes.set("123", "next")
    assert path.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))


def test_notes_frontend_passes_text_as_react_child():
    source = (ROOT / "plugin/dist/index.js").read_text(encoding="utf-8")
    start = source.index('call("get_resume_entry"')
    end = source.index("function ", start)
    component = source[start:end]
    assert '}, note))' in component
    assert "dangerouslySetInnerHTML" not in component
    assert "innerHTML" not in component


@pytest.fixture
def bundle_dirs(tmp_path):
    home, saves, out = (tmp_path / n for n in ("FixturePlayer", "saves", "out"))
    for path in (home, saves, out):
        path.mkdir()
    return home, saves, out


def _collect(dirs, appid="123", **kwargs):
    home, saves, out = dirs
    return bundle.collect_bundle(appid, home=home, libraries=[], save_dir=saves, out=out, **kwargs)


@pytest.mark.parametrize("appid", ["../../etc", "../123", "123/..", "1\0", "", "0", "4294967296"])
def test_bundle_rejects_appid_traversal(bundle_dirs, appid):
    with pytest.raises(ValueError):
        _collect(bundle_dirs, appid)
    assert list(bundle_dirs[2].iterdir()) == []


def test_bundle_skips_linked_subdirectory(bundle_dirs, tmp_path):
    _, saves, out = bundle_dirs
    (saves / "slot.sav").write_bytes(b"safe")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.sav").write_bytes(b"must not be collected")
    link = saves / "linked"
    _dir_link(link, outside)
    try:
        result = _collect(bundle_dirs)
        assert result["file_count"] == 1
        with zipfile.ZipFile(out / result["archive"]) as archive:
            assert [archive.read(n) for n in archive.namelist() if n.startswith("saves/")] == [b"safe"]
    finally:
        link.rmdir() if not link.is_symlink() else link.unlink()


@pytest.mark.parametrize("count,size", [(1, 32 * 1024 * 1024 + 1), (201, 1),
                                         (2, 16 * 1024 * 1024 + 1)])
def test_bundle_file_and_total_caps_leave_no_archive(bundle_dirs, count, size):
    for index in range(count):
        with (bundle_dirs[1] / f"slot{index}.sav").open("wb") as stream:
            stream.truncate(size)
    with pytest.raises(ValueError, match="32 MiB or 200 files"):
        _collect(bundle_dirs)
    assert list(bundle_dirs[2].iterdir()) == []


def test_bundle_manifest_redacts_names_but_preserves_save_bytes(bundle_dirs, tmp_path):
    home, saves, out = bundle_dirs
    account = "7656119" + "1234567890"
    private = home.name + " " + account
    path = saves / (private + ".sav")
    payload = private.encode()
    path.write_bytes(payload)
    library = tmp_path / "steam"
    manifests = library / "steamapps"
    manifests.mkdir(parents=True)
    (library / "userdata" / account).mkdir(parents=True)
    (manifests / "appmanifest_123.acf").write_text('"name" "Fixture ' + private + '"')
    result = bundle.collect_bundle("123", home=home, libraries=[library], save_dir=saves, out=out)
    with zipfile.ZipFile(out / result["archive"]) as archive:
        metadata = archive.read("MANIFEST.json").decode() + json.dumps(result) + str(archive.namelist())
        for identity in (home.name, account, str(home), str(library)):
            assert identity not in metadata
        manifest = json.loads(archive.read("MANIFEST.json"))
        entry = manifest["files"][0]
        assert archive.read(entry["path"]) == payload
        assert entry["sha256"] == hashlib.sha256(payload).hexdigest()
    assert path.read_bytes() == payload


def _release(tmp_path, member=None):
    target = tmp_path / "app"
    target.mkdir()
    (target / "RELEASE.json").write_text(json.dumps({"channel": "public", "version": "0.1.0"}))
    (target / "canary.txt").write_text("previous")
    archive = tmp_path / "continue-pc-0.2.0.zip"
    entries = {"Continue/RELEASE.json": json.dumps({"channel": "public", "version": "0.2.0", "platform": "windows"}),
               "Continue/pc/gamehub_bp.py": "# fixture", "Continue/plugin/main.py": "# fixture",
               "Continue/plugin/dist/index.js": "// fixture", "Continue/LICENSE": "fixture", "Continue/NOTICE.md": "fixture"}
    if member:
        entries[member] = "evil"
    with zipfile.ZipFile(archive, "w") as zipped:
        for name, value in entries.items():
            zipped.writestr(name, value)
    checksum = archive.with_suffix(".zip.sha256")
    checksum.write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name + "\n")
    return target, archive, checksum


@pytest.mark.parametrize("member", ["../evil.txt", "/evil.txt", "Continue/../../evil.txt",
                                      "Continue/..\\evil.txt", "C:/evil.txt", "Continue/file:stream",
                                      "Continue/NUL.txt"])
def test_updater_zip_slip_rejected_before_any_install_change(tmp_path, member):
    target, archive, checksum = _release(tmp_path, member)
    with pytest.raises(ValueError):
        self_update.stage_update_zip(archive, checksum, target)
    assert (target / "canary.txt").read_text() == "previous"
    assert not (tmp_path / "evil.txt").exists()
    assert not list(tmp_path.glob("app.next-*"))
    assert not (tmp_path / "app.prev").exists()


@pytest.mark.parametrize("checksum_text", ["0" * 64, "", "f" * 63, "f" * 64 + "  wrong.zip", "x" * 4097])
def test_updater_bad_hash_never_reaches_archive_inspection(tmp_path, monkeypatch, checksum_text):
    target, archive, checksum = _release(tmp_path)
    checksum.write_text(checksum_text)
    def forbidden(*args):
        pytest.fail("archive inspected before checksum verification")
    monkeypatch.setattr(self_update, "_inspect", forbidden)
    with pytest.raises(ValueError):
        self_update.stage_update_zip(archive, checksum, target)
    assert (target / "canary.txt").read_text() == "previous"


BAD_URLS = ["http://github.com/Alexsander720/continue/releases/download/v0.2.0/a.zip",
            "https://evil.example/a.zip", "https://github.com.evil.example/a.zip",
            "https://objects.githubusercontent.com.evil.example/a.zip",
            "https://github.com@evil.example/a.zip", "https://github.com/other/repo/a.zip",
            "https://github.com/Alexsander720/continue.evil/a.zip",
            "https://github.com/Alexsander720/continue/%2e%2e/a.zip",
            "https://objects.githubusercontent.com:444/a.zip", "file:///tmp/a.zip"]


@pytest.mark.parametrize("url", BAD_URLS)
def test_updater_bad_initial_and_redirect_urls_rejected_without_network(tmp_path, monkeypatch, url):
    def forbidden(*args, **kwargs):
        pytest.fail("network opener constructed for unapproved URL")
    monkeypatch.setattr(self_update.urllib.request, "build_opener", forbidden)
    with pytest.raises(ValueError):
        self_update._download(url, tmp_path / "download.zip", 1024)
    with pytest.raises(ValueError):
        self_update._Redirect().redirect_request(None, None, 302, "redirect", {}, url)
    assert not (tmp_path / "download.zip").exists()


def test_updater_backup_and_failed_swap_rollback(tmp_path, monkeypatch):
    target, archive, checksum = _release(tmp_path)
    original = os.replace
    def fail_swap(source, destination):
        if Path(source).name.startswith("app.next-"):
            raise OSError("synthetic locked installation")
        return original(source, destination)
    with monkeypatch.context() as scoped:
        scoped.setattr(self_update.os, "replace", fail_swap)
        with pytest.raises(OSError):
            self_update.stage_update_zip(archive, checksum, target)
    assert (target / "canary.txt").read_text() == "previous"
    assert not list(tmp_path.glob("app.next-*"))
    self_update.stage_update_zip(archive, checksum, target)
    assert (tmp_path / "app.prev/canary.txt").read_text() == "previous"
    self_update.rollback_update(target)
    assert (target / "canary.txt").read_text() == "previous"
