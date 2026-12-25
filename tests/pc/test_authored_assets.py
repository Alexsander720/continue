"""One pack of pictures serves the Steam Deck and the PC, and an update brings its new pictures to the player."""
import hashlib
import json
import os
from pathlib import Path

import pytest

import public_game_assets
from public_game_assets import packed_pictures, picture_path, renew_once, seed_game_icons, without_links

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "plugin/assets/game_icons"


def make_pack(folder, pictures):
    manifest = {}
    for path, raw in pictures.items():
        appid, name = path.split("/")
        (folder / appid).mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(raw)
        manifest.setdefault(appid, {})[name.split(".")[0]] = path
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_the_shipped_pack():
    pictures = packed_pictures(PACK)
    assert pictures == json.loads((PACK / "manifest.json").read_text(encoding="utf-8")), "an entry without a picture"
    used = {path for rows in pictures.values() for path in rows.values()}
    assert used == {path.relative_to(PACK).as_posix() for path in PACK.glob("*/*")}, "a picture without an entry"
    assert all(key.isascii() for rows in pictures.values() for key in rows), "a key is the id of a fact, not a label"
    for name in ("Sam", "Mike", "Jessica", "Emily", "Matt", "Ashley", "Chris", "Josh"):
        assert "person:" + name in pictures["2172010"]
    raven = PACK / pictures["2322010"]["odin_ravens"]
    assert hashlib.sha256(raven.read_bytes()).hexdigest() == "b963b178ed70d0e445d70a08c78308bd6b7b861c9266ffc37dd77fcd799d60ff"
    for copy in ("game_icons", "rails", "game_styles.json"):
        assert not (ROOT / "pc/assets" / copy).exists(), f"pc/assets/{copy} repeats plugin/assets/{copy}"


def test_the_copy_is_the_pack(tmp_path):
    written = seed_game_icons(PACK, tmp_path)
    pictures = json.loads((tmp_path / "icons/manifest.json").read_text(encoding="utf-8"))
    assert pictures == packed_pictures(PACK)
    paths = {path for rows in pictures.values() for path in rows.values()}
    assert written == len(paths) and all((tmp_path / "icons" / path).read_bytes() == (PACK / path).read_bytes() for path in paths)
    assert not list((tmp_path / "icons").rglob("*.part"))


def test_an_update_replaces_the_pictures_of_the_old_version(tmp_path):
    """Version 0.1 kept what was there: whoever updated would have seen its pictures for ever."""
    data = tmp_path / "data"
    (data / "icons/42").mkdir(parents=True)
    (data / "icons/42/raven.png").write_bytes(b"drawn for 0.1")
    (data / "icons/manifest.json").write_text(json.dumps({"42": {"raven": "42/raven.png", "gone": "42/gone.png"}, "7": {"x": "7/x.png"}}))
    pack = make_pack(tmp_path / "pack", {"42/raven.png": b"drawn anew", "42/stag.png": b"stag"})
    assert seed_game_icons(pack, data) == 2
    assert (data / "icons/42/raven.png").read_bytes() == b"drawn anew"
    assert json.loads((data / "icons/manifest.json").read_text()) == {"42": {"raven": "42/raven.png", "stag": "42/stag.png"}}
    # The next version: one picture drawn anew with the same size, one gone.
    make_pack(pack, {"42/raven.png": b"drawn ANEW"})
    os.utime(pack / "42/raven.png", (5, 5))
    assert seed_game_icons(pack, data) == 1
    assert (data / "icons/42/raven.png").read_bytes() == b"drawn ANEW"


def test_the_second_start_reads_no_pictures(tmp_path, monkeypatch):
    pack = make_pack(tmp_path / "pack", {"42/a.png": b"a", "42/b.png": b"b"})
    assert seed_game_icons(pack, tmp_path) == 2
    monkeypatch.setattr(public_game_assets, "_write", lambda *_: pytest.fail("nothing has changed"))
    assert seed_game_icons(pack, tmp_path) == 0
    monkeypatch.undo()
    (tmp_path / "icons/42/a.png").unlink()
    assert seed_game_icons(pack, tmp_path) == 1


def test_a_picture_of_a_reader_is_compared_once_after_a_start(tmp_path, monkeypatch):
    source, copy = tmp_path / "cross.png", tmp_path / "data/icons/_ddsaves/x/cross.png"
    copy.parent.mkdir(parents=True)
    source.write_bytes(b"new")
    copy.write_bytes(b"old")
    renew_once(source, copy, tmp_path / "data")
    assert copy.read_bytes() == b"new"
    monkeypatch.setattr(public_game_assets, "renew", lambda *_: pytest.fail("compared already"))
    renew_once(source, copy, tmp_path / "data")


def test_a_picture_that_could_not_be_written_is_tried_again(tmp_path, monkeypatch):
    pack = make_pack(tmp_path / "pack", {"42/a.png": b"a", "42/b.png": b"b"})
    write = public_game_assets._write

    def busy(path, raw):
        if path.name == "a.png":
            raise PermissionError("an antivirus looks at it")
        write(path, raw)

    monkeypatch.setattr(public_game_assets, "_write", busy)
    assert seed_game_icons(pack, tmp_path) == 1
    monkeypatch.undo()
    assert seed_game_icons(pack, tmp_path) == 1
    assert (tmp_path / "icons/42/a.png").read_bytes() == b"a"


def test_paths_of_a_manifest(tmp_path):
    good = {"42/raven.png": "42", "42/Raven-2_b.svg": 42}
    assert all(picture_path(path, appid) == path for path, appid in good.items())
    for bad in ("43/raven.png", "42/../raven.png", "../42/raven.png", "42\\raven.png", "/42/raven.png", "42/raven.exe", "42/.png", "42/a/b.png", "42/", "", None, 5):
        assert picture_path(bad, "42") is None, bad
    pack = make_pack(tmp_path / "pack", {"42/a.png": b"a"})
    (tmp_path / "secret.png").write_bytes(b"secret")
    (pack / "manifest.json").write_text(json.dumps({"42": {"a": "42/a.png", "b": "../secret.png", "c": "42/missing.png"}, "7": {"a": "42/a.png"}}))
    assert packed_pictures(pack) == {"42": {"a": "42/a.png"}}


def test_links_in_the_data_folder_are_not_followed(tmp_path):
    outside, data = tmp_path / "outside", tmp_path / "data"
    outside.mkdir()
    (data / "icons").mkdir(parents=True)
    assert without_links(data / "icons/42/a.png", data) and not without_links(outside, data)
    try:
        (data / "icons/42").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("links need a permission here")
    assert not without_links(data / "icons/42/a.png", data)
    seed_game_icons(make_pack(tmp_path / "pack", {"42/a.png": b"a"}), data)
    assert not list(outside.iterdir())
