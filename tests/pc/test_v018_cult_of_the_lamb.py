"""Cult of the Lamb inside the plugin: files it finds, files it refuses, its words and pictures."""
import importlib
import json
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin/py_modules"
sys.path[:0] = [str(MODULES), str(ROOT)]
from ddsaves import _lz4
from games.cult_of_the_lamb.test_reader import compressed, metadata, pack, quest, world

# Independently encrypted synthetic fixtures, AES-128-CBC/PKCS7. No real saves.
ENCRYPTED = {
    "mp": "45000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f0a00eb008da4a1e202caa1b26690715d438f6350ef3fe992e11acd0efe4a5e8ee144f2673cfd94122d18350dd19ea0c830a1556254ed54a4ef0fa6b686c7ab62228223c171f4900c2d04b96bfc2107cc1869cea46cd2cd6ab871feba6d45e2bf715a53c1993513e1aea18ab8c5d39d58",
    "lz4": "45000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f439cc132573d161b3f47d8f466aa561f2320c325143a83d4ee2d01fff753030126d6e12a308cac04b00d8cadb5dc48727e24aad10bac080da3cba19d1ee0c33e0041ec0508202682f65344ddae4df4a7ec8c4d40ef0ef981d8699efc54269879f328d7a50fb51960ce470c5155a68a9dd11b7be3e1f09b67c6773ddacc9e0d1d",
    "json": "45000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1fd0f36aa085c2d62e8d44255e1efeadae8a3f931bf9f98e65ae7eb3c67b58033515419124e34da1308e5081b13db118a7a76f0f6beea0320e3372c75d613f52c1cddc680e781e60162486fbaec88ad53c",
}


@pytest.fixture
def cotl():
    return importlib.import_module("ddsaves.cult_of_the_lamb")


def write(tmp_path, data, name="meta_0.mp"):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_runtime_export_registration_and_stdlib_isolation():
    import deck_saves
    from public_game_assets import ALLOWED_APPIDS
    assert 1313140 in deck_saves.READERS
    assert 1313140 in ALLOWED_APPIDS
    assert (ROOT / "pc/public_game_assets.py").read_bytes() == (MODULES / "public_game_assets.py").read_bytes()
    script = "import sys;sys.path.insert(0,sys.argv[1]);from ddsaves.cult_of_the_lamb import decode;assert decode(b'\\x91\\x01',9)==[1]"
    result = subprocess.run([sys.executable, "-I", "-S", "-c", script, str(MODULES)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("kind", ENCRYPTED)
def test_independently_encrypted_synthetic(cotl, tmp_path, kind):
    p = write(tmp_path, bytes.fromhex(ENCRYPTED[kind]), "meta_0.json" if kind == "json" else "meta_0.mp")
    card = cotl.read(p)
    assert {key: card["progress"][key] for key in ("day", "followers", "play_seconds")} == {"day": 12, "followers": 3, "play_seconds": 3661.5}
    assert card["place"] == "Day 12"
    assert [f["value"] for f in card["facts"][:2]] == ["3", "1 h 1 min"]
    assert "synthetic" not in json.dumps(card)


@pytest.mark.parametrize("language", ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn"))
def test_languages_and_sandbox_contract(cotl, tmp_path, monkeypatch, language):
    from reader_sandbox import validate_card
    monkeypatch.setenv("CONTINUE_LANG", language)
    word = json.loads((MODULES / "ddsaves/data/cult_of_the_lamb.json").read_text(encoding="utf-8"))["word"]
    path = write(tmp_path, compressed(metadata(bishops=(True, False, False, False))))
    write(tmp_path, compressed(world(PlayerFoundRelics=[1, 2], Objectives=[quest(32)])), "slot_0.mp")
    card = cotl.read(path)
    clean = validate_card(card)
    assert clean["facts"] == card["facts"]
    assert card["place"] == word["day"][language].replace("{0}", "12")
    assert card["objective"] and card["chapter"]
    assert card["facts"][0]["label"] == word["followers"][language]
    group = card["facts"][-1]["groups"][0]
    assert group["label"] == word["collection"][language]
    assert [row["name"] for row in group["people"]] == [word["bishops"][language], word["relics"][language]]
    if language in ("en", "de", "es", "pt-br", "zh-cn"):
        assert not re.search(r"[\u0400-\u04ff]", json.dumps(card, ensure_ascii=False))


@pytest.mark.parametrize("index,bad", [(4, True), (4, -1), (1, 1.5), (1, None), (6, float("nan")), (6, float("inf")), (6, -1), (6, True)])
def test_invalid_metadata_values_are_empty(cotl, tmp_path, index, bad):
    value = metadata()
    value[index] = bad
    card = cotl.read(write(tmp_path, pack(value)))
    assert not card["facts"] and not card["progress"] and card["reason"]


def test_plain_json_and_personal_text_omitted(cotl, tmp_path):
    value = {"Day": 12, "FollowerCount": 3, "PlayTime": 3661.5, "CultName": "synthetic-private-text"}
    card = cotl.read(write(tmp_path, json.dumps(value).encode(), "meta_0.json"))
    assert [fact["id"] for fact in card["facts"]] == ["followers", "play_seconds"]
    assert "synthetic-private-text" not in json.dumps(card)


def test_truncation_fuzz_malformed_compression_and_padding(cotl, tmp_path):
    path = tmp_path / "meta_0.mp"
    fixture = bytes.fromhex(ENCRYPTED["lz4"])
    invalid = [fixture[:i] for i in range(len(fixture))]
    invalid += [fixture[:-1] + bytes([fixture[-1] ^ 1]), b"\xdd\xff\xff\xff\xff", b"\xdf\xff\xff\xff\xff",
                b"\x91" * 70 + b"\xc0", b"\x92\xd6\x62\xce\x7f\xff\xff\xc4\x00",
                b'{"Day":12,"FollowerCount":3}', b"\xc1", b"\x91\x01\x00",
                b"[", b"null", b"{}", b"", b"E" * 49]
    rng = random.Random(1313140)
    invalid += [rng.randbytes(rng.randrange(1, 300)) for _ in range(256)]
    for payload in invalid:
        path.write_bytes(payload)
        card = cotl.read(path)
        assert card["facts"] == [] and card["progress"] == {}, payload.hex()[:24]


def test_messagepack_and_lz4_bombs_are_rejected(cotl):
    for payload in (b"\xdd\xff\xff\xff\xff", b"\xdf\xff\xff\xff\xff", b"\x91" * 1000 + b"\xc0"):
        with pytest.raises(ValueError):
            cotl.decode(payload, cotl.MAX_WORLD)
    for payload, size in ((b"\x00\x00\x00", 4), (b"\xf0\xff", 1), (b"\x10x\x01\x00", 4), (b"", _lz4.MAX_SIZE + 1)):
        with pytest.raises(ValueError):
            _lz4.unpack(payload, size)


def test_read_caps_missing_and_invalid_paths(cotl, tmp_path):
    path = tmp_path / "meta_0.mp"
    with path.open("wb") as out:
        out.truncate(64 * 1024 * 1024 + 1)
    assert not cotl.read(path)["facts"]
    path.write_bytes(b"x" * (cotl.MAX_META + 1))
    assert not cotl.read(path)["facts"]
    for p in (tmp_path / "missing", "bad\x00path", 42):
        assert not cotl.read(p)["facts"]


def test_discovery_windows_proton_slots_and_backup_preference(cotl, tmp_path, monkeypatch):
    windows = tmp_path / "windows"
    proton = tmp_path / "proton"
    for root, day in ((windows, 11), (proton, 12)):
        folder = root / cotl.SUB
        folder.mkdir(parents=True)
        p = write(folder, pack(metadata(day=day)))
        os.utime(p, (day, day))
        (folder / "slot_0.mp").write_bytes(b"\xc0")
        backup = write(folder, pack(metadata(day=999)), "meta_10.mp")
        os.utime(backup, (99, 99))
    monkeypatch.setenv("USERPROFILE", str(windows))
    monkeypatch.setattr(cotl, "proton_user", lambda appid: [proton] if appid == 1313140 else [])
    assert cotl.read()["progress"]["day"] == 12
    assert cotl.read(windows / cotl.SUB)["progress"]["day"] == 11
    assert cotl.read(windows / cotl.SUB / "slot_0.mp")["progress"]["day"] == 11
    assert cotl.read(windows / cotl.SUB / "meta_10.mp")["progress"]["day"] == 999


@pytest.mark.parametrize("directory", [False, True])
def test_symlink_and_ancestor_guard(cotl, tmp_path, directory):
    real = tmp_path / "real"
    real.mkdir()
    path = write(real, pack(metadata()))
    link = tmp_path / ("linked-dir" if directory else "meta_0.mp")
    try:
        link.symlink_to(real if directory else path, target_is_directory=directory)
    except OSError:
        pytest.skip("host does not permit creating symbolic links")
    candidate = link / "meta_0.mp" if directory else link
    assert cotl.read(candidate)["facts"] == []
    assert cotl.read(link)["facts"] == []


def test_reparse_ancestor_guard_even_without_symlink_privilege(cotl, tmp_path, monkeypatch):
    path = write(tmp_path, pack(metadata()))
    original = getattr(Path, "is_junction", None)
    monkeypatch.setattr(Path, "is_junction", lambda p: p == tmp_path or bool(original and original(p)), raising=False)
    assert cotl.read(path)["facts"] == []


def test_the_table_says_where_it_comes_from_and_every_fact_has_a_picture():
    source = json.loads((MODULES / "ddsaves/data/cult_of_the_lamb.json").read_text(encoding="utf-8"))
    for name in ("resources.assets", "Managed/Assembly-CSharp.dll"):
        assert re.fullmatch("[0-9a-f]{64}", source["_source"]["files"]["Cult Of The Lamb_Data/" + name])
    pictures = json.loads((ROOT / "plugin/assets/game_icons/manifest.json").read_text(encoding="utf-8"))["1313140"]
    for key in ("completion", "woolhaven", "followers", "play_seconds", "bishops", "tarot", "relics", "forms", "fleeces", "doctrines", "robes", "lore"):
        data = (ROOT / "plugin/assets/game_icons" / pictures[key]).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", data[16:24]) == (256, 256)


@pytest.mark.skipif(os.name != "nt", reason="Windows junction test")
def test_real_windows_junction_ancestor(cotl, tmp_path):
    real = tmp_path / "real-junction-target"
    real.mkdir()
    write(real, pack(metadata()))
    link = tmp_path / "junction"
    result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(real)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        pytest.skip("host does not permit creating directory junctions")
    try:
        assert getattr(link.lstat(), "st_file_attributes", 0) & 0x400
        assert cotl.read(link / "meta_0.mp")["facts"] == []
        assert cotl.read(link)["facts"] == []
    finally:
        link.rmdir()  # Remove the junction itself; preserve its target.



def test_messagepack_preferred_over_newer_legacy_json(cotl, tmp_path):
    mp = write(tmp_path, pack(metadata(day=12)))
    legacy = write(tmp_path, json.dumps({"Day": 99, "FollowerCount": 3, "PlayTime": 1}).encode(), "meta_0.json")
    os.utime(mp, (10, 10))
    os.utime(legacy, (20, 20))
    assert cotl.read(tmp_path)["progress"]["day"] == 12


def test_junction_guard_without_python312_method(cotl, tmp_path, monkeypatch):
    path = write(tmp_path, pack(metadata()))
    original = Path.lstat
    class Reparse:
        st_file_attributes = 0x400
    if hasattr(Path, "is_junction"):
        monkeypatch.delattr(Path, "is_junction")
    monkeypatch.setattr(Path, "lstat", lambda p: Reparse() if p == tmp_path else original(p))
    assert cotl.read(path)["facts"] == []


def test_runtime_read_has_no_writes_or_network(cotl, tmp_path):
    path = write(tmp_path, bytes.fromhex(ENCRYPTED["lz4"]))
    script = r"""
import sys, os
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
def audit(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'subprocess.Popen'):
        raise AssertionError('runtime external effect')
    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
        raise AssertionError('runtime attempted write')
sys.addaudithook(audit)
from ddsaves.cult_of_the_lamb import read
card = read(sys.argv[2])
assert card['progress']['day'] == 12
assert [fact['id'] for fact in card['facts']] == ['followers', 'play_seconds', 'collection']
"""
    result = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", script, str(MODULES), str(path)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_legacy_json_with_utf8_bom(cotl, tmp_path):
    payload = bytes.fromhex("efbbbf") + json.dumps({"Day": 12, "FollowerCount": 3, "PlayTime": 3661.5}).encode()
    assert cotl.read(write(tmp_path, payload, "meta_0.json"))["progress"]["day"] == 12
