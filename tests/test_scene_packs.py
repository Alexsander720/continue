"""Scene packs: synthetic manifests and stub videos only, always inside tmp_path."""
import json
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugin/py_modules"), str(ROOT / "tools")]
import make_scene_pack
import scene_packs

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"v" * 64
APP = 2651280


def spec(**changes):
    value = {"schema": 1, "appid": APP, "id": "city", "version": "1", "name": {"en": "City", "ru": "Город"}, "scenes": [
        {"id": "day", "name": {"en": "Day"}, "files": {"wide": "day-wide.mp4", "tv": "day-tv.mp4"}, "focus_y": 32, "from": "07:00"},
        {"id": "sunset", "name": {"en": "Sunset"}, "files": {"wide": "sunset.mp4"}, "from": "17:00"},
        {"id": "night", "name": {"en": "Night"}, "files": {"tv": "night.mp4"}, "from": "20:00"}]}
    value.update(changes)
    return value


def names(value):
    return sorted({f for s in value["scenes"] for f in s["files"].values()})


def pack(path, value=None, extra=(), content=None, prefix=""):
    value = value or spec()
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(prefix + "scene.json", json.dumps(value))
        for name in names(value):
            z.writestr(prefix + name, (content or {}).get(name, MP4))
        for name, data in extra:
            z.writestr(name, data)
    return path


def test_import_card_media_and_replacement(tmp_path):
    result = scene_packs.import_zip(tmp_path, pack(tmp_path / "a.zip", prefix="City pack/"), APP)
    assert result["ok"] and result["mode"] == "scene:city" and result["scenes"] == 3
    [media] = scene_packs.media(tmp_path, APP, "ru")
    assert media["mode"] == "scene:city" and media["name"] == "Город"
    assert [s["from"] for s in media["scenes"]] == [420, 1020, 1200]
    assert media["scenes"][0]["files"]["tv"].startswith(f"scenes/{APP}/city/day-tv.mp4?v=")
    assert media["scenes"][1]["name"] == "Sunset" and media["scenes"][1]["focus_y"] == 40
    single = spec(scenes=[{"id": "only", "name": "Only", "files": {"wide": "only.webm"}}])
    result = scene_packs.import_zip(tmp_path, pack(tmp_path / "b.zip", single, content={"only.webm": b"\x1a\x45\xdf\xa3" + b"v" * 20}))
    assert result["mode"] == "scene:city/only"
    assert sorted(p.name for p in (tmp_path / f"scenes/{APP}").iterdir()) == ["city"]
    assert sorted(p.name for p in (tmp_path / f"scenes/{APP}/city").iterdir()) == ["only.webm", "scene.json"]
    assert scene_packs.media(tmp_path, APP)[0]["mode"] is None


def test_pack_limit_rejects_ninth_but_allows_replacement(tmp_path):
    for index in range(8):
        scene_packs.import_zip(tmp_path, pack(tmp_path / 'pack.zip', spec(id=f'a{index}')))
    root = tmp_path / f'scenes/{APP}'
    assert len(scene_packs.media(tmp_path, APP)) == 8
    ninth = pack(tmp_path / 'continue-scene-ninth.zip', spec(id='z-ninth'))
    with pytest.raises(ValueError, match='^limit$'):
        scene_packs.import_zip(tmp_path, ninth)
    assert scene_packs.import_from_downloads(tmp_path, APP, [tmp_path]) == {'ok': False, 'error': 'limit'}
    assert sorted(p.name for p in root.iterdir()) == [f'a{i}' for i in range(8)]
    replacement = pack(tmp_path / 'replacement.zip', spec(id='a7', name={'en': 'Replaced'}))
    assert scene_packs.import_zip(tmp_path, replacement)['ok']
    installed = scene_packs.media(tmp_path, APP)
    assert len(installed) == 8 and installed[-1]['name'] == 'Replaced'


def test_missing_video_hides_only_its_scene(tmp_path):
    scene_packs.import_zip(tmp_path, pack(tmp_path / "a.zip"))
    os.remove(tmp_path / f"scenes/{APP}/city/night.mp4")
    [media] = scene_packs.media(tmp_path, APP)
    assert [s["mode"] for s in media["scenes"]] == ["scene:city/day", "scene:city/sunset"]
    (tmp_path / f"scenes/{APP}/city/scene.json").write_text("{", encoding="utf-8")
    assert scene_packs.media(tmp_path, APP) == [] and scene_packs.media(tmp_path / "none", APP) == []


@pytest.mark.parametrize("change", [
    {"schema": 2}, {"appid": 0}, {"appid": True}, {"appid": str(APP)}, {"id": "../x"}, {"id": "City"}, {"id": ""},
    {"name": {}}, {"name": {"en": "<b>"}}, {"scenes": []}, {"scenes": [{}] * 13},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "../a.mp4"}}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.exe"}}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4", "phone": "b.mp4"}}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4"}, "focus_y": 101}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4"}, "from": "24:00"}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4"}, "from": "07:00"}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4"}, "from": "07:00"}, {"id": "b", "name": "B", "files": {"wide": "a.mp4"}}]},
    {"scenes": [{"id": "a", "name": "A", "files": {"wide": "a.mp4"}}] * 2},
])
def test_bad_manifest_is_rejected(change):
    with pytest.raises(ValueError):
        scene_packs.validate(spec(**change))


def test_rejected_archive_keeps_the_installed_pack(tmp_path, monkeypatch):
    scene_packs.import_zip(tmp_path, pack(tmp_path / "good.zip"))
    before = sorted((p.name, p.stat().st_size) for p in (tmp_path / f"scenes/{APP}/city").iterdir())
    bad = [pack(tmp_path / "fake.zip", content={"day-tv.mp4": b"MZ" + b"x" * 60}),
           pack(tmp_path / "two.zip", extra=[("other/scene.json", "{}")]),
           pack(tmp_path / "deep.zip", prefix="../")]
    missing = tmp_path / "missing.zip"
    with zipfile.ZipFile(missing, "w") as z:
        z.writestr("scene.json", json.dumps(spec()))
    link = tmp_path / "link.zip"
    with zipfile.ZipFile(link, "w") as z:
        z.writestr("scene.json", json.dumps(spec()))
        for name in names(spec()):
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o120777 << 16
            z.writestr(info, MP4)
    for archive in (*bad, missing, link):
        with pytest.raises(ValueError):
            scene_packs.import_zip(tmp_path, archive)
    with pytest.raises(ValueError, match="other_game"):
        scene_packs.import_zip(tmp_path, tmp_path / "good.zip", 10)
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(scene_packs.shutil, "disk_usage", lambda _p: usage._replace(free=100))
    with pytest.raises(ValueError, match="no_space"):
        scene_packs.import_zip(tmp_path, tmp_path / "good.zip")
    assert before == sorted((p.name, p.stat().st_size) for p in (tmp_path / f"scenes/{APP}/city").iterdir())
    assert [p.name for p in (tmp_path / f"scenes/{APP}").iterdir()] == ["city"]


def test_unlisted_files_are_never_extracted(tmp_path):
    scene_packs.import_zip(tmp_path, pack(tmp_path / "a.zip", extra=[("run.exe", b"MZ"), ("../../evil.mp4", MP4)]))
    assert not list(tmp_path.rglob("run.exe")) and not list(tmp_path.parent.rglob("evil.mp4"))


def test_downloads_import_picks_this_game_and_reports_reason(tmp_path):
    downloads, data = tmp_path / "Downloads", tmp_path / "data"
    downloads.mkdir()
    assert scene_packs.import_from_downloads(data, APP, [downloads]) == {"ok": False, "error": "not_found"}
    pack(downloads / "continue-scene-10-x-1.zip", spec(appid=10))
    pack(downloads / "city.zip")
    assert scene_packs.import_from_downloads(data, APP, [downloads])["error"] == "not_found"
    (downloads / "continue-scene-broken.zip").write_bytes(b"PK")
    assert scene_packs.import_from_downloads(data, APP, [downloads])["error"] == "damaged"
    archive = pack(downloads / f"continue-scene-{APP}-city-1.zip")
    os.utime(archive, (1, 1))
    assert scene_packs.import_from_downloads(data, APP, [downloads, tmp_path / "none"])["ok"]
    assert archive.exists()


def test_remove_deletes_only_the_installed_copy(tmp_path):
    archive = pack(tmp_path / "a.zip")
    scene_packs.import_zip(tmp_path, archive)
    for bad in ("..", "../city", "", None, "nope"):
        assert scene_packs.remove(tmp_path, APP, bad)["error"] == "not_found"
    assert scene_packs.remove(tmp_path, APP, "city") == {"ok": True}
    assert archive.exists() and not list((tmp_path / f"scenes/{APP}").iterdir())


@pytest.mark.skipif(os.name != "nt", reason="only Windows locks an open video")
def test_player_releasing_late_does_not_block_update_or_removal(tmp_path, monkeypatch):
    archive = pack(tmp_path / "a.zip")
    scene_packs.import_zip(tmp_path, archive)
    video = tmp_path / f"scenes/{APP}/city/day-wide.mp4"
    for change in (lambda: scene_packs.import_zip(tmp_path, archive), lambda: scene_packs.remove(tmp_path, APP, "city")):
        playing = open(video, "rb")
        threading.Timer(0.6, playing.close).start()
        assert change()["ok"]
    scene_packs.import_zip(tmp_path, archive)
    monkeypatch.setattr(scene_packs, "RELEASE_SECONDS", 0.3)
    with open(video, "rb"):
        assert scene_packs.remove(tmp_path, APP, "city") == {"ok": False, "error": "busy"}
        assert scene_packs.import_from_downloads(tmp_path, APP, [tmp_path / "zips"])["error"] == "not_found"
        with pytest.raises(ValueError, match="busy"):
            scene_packs.import_zip(tmp_path, archive)
    assert video.is_file() and [x.name for x in video.parent.parent.iterdir()] == ["city"]


def test_interrupted_import_leftovers_are_removed(tmp_path):
    root = tmp_path / f"scenes/{APP}"
    (root / ".import-dead").mkdir(parents=True)
    (root / ".import-dead/x.mp4").write_bytes(MP4)
    scene_packs.import_zip(tmp_path, pack(tmp_path / "a.zip"))
    assert [p.name for p in root.iterdir()] == ["city"]


def test_mode_grammar():
    assert all(map(scene_packs.valid_mode, ("scene:city", "scene:city/day", "scene:a-1/b-2")))
    assert not any(map(scene_packs.valid_mode, ("scene:", "scene:../x", "scene:a/b/c", "scene:A", "scene:a\n", None, 1, ["scene:a"])))


def test_failed_publication_and_rollback_preserve_backup(tmp_path, monkeypatch):
    archive = pack(tmp_path / "pack.zip")
    scene_packs.import_zip(tmp_path, archive)
    root = tmp_path / f"scenes/{APP}"
    old = (root / "city/scene.json").read_bytes()
    replace = os.replace

    def fail(source, target):
        if Path(source).name.startswith((".import-", ".previous-")):
            raise OSError("injected publication/rollback failure")
        return replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(scene_packs.os, "replace", fail)
        with pytest.raises(OSError):
            scene_packs.import_zip(tmp_path, archive)
        backup = root / ".previous-pack-city"
        assert (backup / "scene.json").read_bytes() == old
        with pytest.raises(OSError):
            scene_packs._sweep(root)
        assert (backup / "scene.json").read_bytes() == old
    scene_packs._sweep(root)
    assert (root / "city/scene.json").read_bytes() == old
    assert sorted(p.name for p in root.iterdir()) == ["city"]


@pytest.mark.parametrize("published", [False, True])
def test_crash_between_swap_steps_recovers_previous_pack(tmp_path, published):
    archive = pack(tmp_path / "pack.zip")
    scene_packs.import_zip(tmp_path, archive)
    root = tmp_path / f"scenes/{APP}"
    os.replace(root / "city", root / ".previous-pack-city")
    if published:
        (root / "city").mkdir()
        (root / "city/unconfirmed").write_bytes(b"new")
    legacy = root / ".previous-unknown"
    legacy.mkdir()
    (legacy / "only-copy").write_bytes(b"keep")
    assert scene_packs.media(tmp_path, APP)  # restart's first card read recovers the swap
    assert not (root / "city/unconfirmed").exists()
    assert (legacy / "only-copy").read_bytes() == b"keep"


@pytest.mark.parametrize("directory", [False, True])
def test_archive_entry_limit_counts_ignored_files_and_directories(tmp_path, monkeypatch, directory):
    archive = pack(tmp_path / "pack.zip", extra=[
        (f"ignored-{n}" + ("/" if directory else ".txt"), b"") for n in range(scene_packs.MAX_ENTRIES)])
    monkeypatch.setattr(scene_packs, "validate", lambda *a: pytest.fail("manifest processed before entry limit"))
    with pytest.raises(ValueError, match="archive_entries"):
        scene_packs.import_zip(tmp_path, archive)
    assert not (tmp_path / "scenes").exists()


@pytest.mark.parametrize("in_memory", [False, True])
def test_archive_size_rejected_before_zip_open(tmp_path, monkeypatch, in_memory):
    import io
    archive = pack(tmp_path / "pack.zip")
    value = io.BytesIO(archive.read_bytes()) if in_memory else archive
    monkeypatch.setattr(scene_packs, "MAX_ARCHIVE", archive.stat().st_size - 1)
    monkeypatch.setattr(scene_packs.zipfile, "ZipFile", lambda *a: pytest.fail("oversize ZIP opened"))
    with pytest.raises(ValueError, match="archive_size"):
        scene_packs.import_zip(tmp_path, value)


def test_archive_growth_is_bounded(tmp_path, monkeypatch):
    import io
    stream = io.BytesIO(b"x" * 16)
    monkeypatch.setattr(scene_packs, "MAX_ARCHIVE", 16)
    with scene_packs._archive_stream(stream) as bounded:
        stream.seek(0, 2)
        stream.write(b"more")
        bounded.seek(0)
        with pytest.raises(ValueError, match="archive_size"):
            bounded.read()


def test_archive_limits_accept_exact_boundaries(tmp_path, monkeypatch):
    archive = pack(tmp_path / "pack.zip", extra=[("ignored/", b"")])
    monkeypatch.setattr(scene_packs, "MAX_ARCHIVE", archive.stat().st_size)
    with zipfile.ZipFile(archive) as z:
        monkeypatch.setattr(scene_packs, "MAX_ENTRIES", len(z.infolist()))
    assert scene_packs.import_zip(tmp_path, archive)["ok"]


def test_card_recovery_never_sweeps_a_linked_root(tmp_path):
    outside = tmp_path / "other-folder"
    (outside / ".import-only-copy").mkdir(parents=True)
    valuable = outside / ".import-only-copy/keep.txt"
    valuable.write_bytes(b"keep")
    scenes = tmp_path / "scenes"
    scenes.mkdir()
    try:
        (scenes / str(APP)).symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert scene_packs.media(tmp_path, APP) == []
    assert valuable.read_bytes() == b"keep"


def test_builder_output_imports(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "scene.json").write_text(json.dumps(spec()), encoding="utf-8")
    for name in names(spec()):
        (source / name).write_bytes(MP4)
    archive = make_scene_pack.build(source, tmp_path / "out")
    assert scene_packs.ZIP_NAME.fullmatch(archive.name)
    assert scene_packs.import_zip(tmp_path / "data", archive, APP)["ok"]
    (source / "night.mp4").write_bytes(b"not a video")
    with pytest.raises(ValueError):
        make_scene_pack.build(source, tmp_path / "out")


def test_plugin_rpc_round_trip(tmp_path):
    """Import, card, choice and removal through the real plugin class in a clean interpreter."""
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    pack(downloads / f"continue-scene-{APP}-city-1.zip")
    code = """
import asyncio, json, logging, sys, types
from pathlib import Path
root, tmp = Path(sys.argv[1]), Path(sys.argv[2])
stub = types.ModuleType("decky"); stub.DECKY_PLUGIN_RUNTIME_DIR = str(tmp / "data"); stub.logger = logging.getLogger("x")
stub.DECKY_PLUGIN_SETTINGS_DIR = str(tmp / "data"); stub.DECKY_USER_HOME = str(tmp); (tmp / "data").mkdir()
sys.modules["decky"] = stub; sys.path[:0] = [str(root / "plugin/py_modules"), str(root / "plugin")]
sys.modules["aiohttp"] = types.ModuleType("aiohttp")
import main, profile_sync
profile_sync.default_exchange_dirs = lambda *a: [("Downloads", tmp / "Downloads")]
async def run():
    p, app = main.Plugin(), 2651280
    got = await p.import_scene_pack(app)
    assert got["ok"] and got["mode"] == "scene:city", got
    assert await p.set_game_bg(app, got["mode"])
    assert await p.set_game_bg(app, "scene:../x") is None
    card = await p.get_card(app, "x")
    assert card["bg_mode"] == "scene:city" and card["media"]["scene_packs"][0]["scenes"][0]["mode"] == "scene:city/day", card
    assert not (await p.set_setting("game_bg", {str(app): "scene:/"}) or {}).get("game_bg", {}).get(str(app)) == "scene:/"
    assert (await p.remove_scene_pack(app, "city"))["ok"]
    card = await p.get_card(app, "x")
    assert card["bg_mode"] == "auto" and "scene_packs" not in (card.get("media") or {}), card
asyncio.run(run())
"""
    result = subprocess.run([sys.executable, "-c", code, str(ROOT), str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr[-2000:]


@pytest.mark.skipif(not shutil.which("node"), reason="node is required")
def test_frontend_schedule_cut_and_loop(tmp_path):
    source = (ROOT / "plugin/dist/index.js").read_text(encoding="utf-8")
    block = source[source.index("// BEGIN SCENE PACKS"):source.index("// END SCENE PACKS")]
    tail = source[source.index("function pickVideo("):source.index("// BEGIN SFW POLICY")]
    script = tmp_path / "scenes.cjs"
    script.write_text("""
const assert = require('node:assert/strict');
let size = [1280, 800];
const uiDocument = () => ({defaultView: {innerWidth: size[0], innerHeight: size[1]}});
const t = (key, name) => key + '|' + name;
""" + block + tail + """
const media = {trl: 'trailer.mp4', scene_packs: [{mode: 'scene:c', name: 'C', scenes: [
  {mode: 'scene:c/n', name: 'N', from: 1200, files: {tv: 'scenes/1/c/n.mp4'}, focus_y: 68},
  {mode: 'scene:c/d', name: 'D', from: 420, files: {wide: 'scenes/1/c/dw.mp4', tv: 'scenes/1/c/dt.mp4'}, focus_y: 32}]}]};
const at = (h, m) => pickScene(media, 'scene:c', new Date(2026, 0, 1, h, m)).mode;
assert.deepEqual([at(6, 59), at(7, 0), at(19, 59), at(20, 0), at(0, 0)], ['scene:c/n', 'scene:c/d', 'scene:c/d', 'scene:c/n', 'scene:c/n']);
assert.equal(pickVideo(media, 'scene:c/d', 'always', true, true), 'scenes/1/c/dt.mp4');
size = [3440, 1440];
assert.equal(pickVideo(media, 'scene:c/d', 'always', true, true), 'scenes/1/c/dw.mp4');
assert.equal(pickVideo(media, 'scene:c/n', 'always', true, true, true), 'scenes/1/c/n.mp4');
assert.equal(pickVideo(media, 'scene:c/d', 'off', true, true), null);
assert.equal(pickVideo(media, 'scene:gone', 'always', true, true), null);
assert.deepEqual(sceneOptions(media).map(o => o.data), ['scene:c', 'scene:c/n', 'scene:c/d']);
const video = {duration: 80, currentTime: 50};
limitVideoWindow(video, media, 'scenes/1/c/dw.mp4', true); assert.equal(video.currentTime, 50);
limitVideoWindow(video, media, 'media/1.mp4', true); assert.equal(video.currentTime, 0);
""", encoding="utf-8")
    result = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
