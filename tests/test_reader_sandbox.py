"""reader_sandbox: appid discovery, card validation, and (where bubblewrap exists) real isolation."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
sys.path.insert(0, str(PY_MODULES))
sys.modules.setdefault("decky", types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR=tempfile.gettempdir(), logger=None))

import reader_sandbox  # noqa: E402

def _have_bwrap():
    status = reader_sandbox.status()
    if not status["sandboxed"]:
        return False
    try:
        probe = reader_sandbox.sandbox_exec([status["python"], "-I", "-B", "-c", "pass"], [], [], {}, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


HAVE_BWRAP = _have_bwrap()
PROBE_APPID = 4000000001
PROBE_SUB = f"steamapps/compatdata/{PROBE_APPID}/pfx/drive_c/users/steamuser/AppData/LocalLow/Probe"
NATIVE_SUB = ".config/ContinueSandboxTest"
PROBE_READER = f'''"""Synthetic reader used only by the sandbox tests."""
import json
from ddsaves._common import deck_home, empty, fact, finish, newest, proton_user
APPID = {PROBE_APPID}
NATIVE_DIRS = ({NATIVE_SUB!r},)
def read(path_or_dir=None):
    roots = [deck_home() / sub for sub in NATIVE_DIRS]
    roots += [d / "AppData/LocalLow/Probe" for d in proton_user(APPID)]
    path = next((p for d in roots for p in [newest(d.glob("*.json"))] if p), None)
    if path is None:
        return empty("no probe save")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty("bad probe save")
    return finish({{"place": None, "chapter": None, "objective": None, "progress": {{"day": data["day"]}},
                   "facts": [fact("sun", "День", data["day"], id="day")], "proven": ["day"], "unproven": []}}, path)
'''


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_parent_bounds_noisy_child_and_reaps_it(monkeypatch, stream):
    # Keep writing and then sleep: a successful test must actively kill the child.
    command = [sys.executable, "-I", "-B", "-c",
               f"import os,time\nfor i in range(1024): os.write({1 if stream == 'stdout' else 2}, b'x'*65536)\ntime.sleep(30)"]
    monkeypatch.setattr(reader_sandbox, "sandbox_argv", lambda *args: command)
    original = subprocess.Popen
    children = []

    def start(*args, **kwargs):
        child = original(*args, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(reader_sandbox.subprocess, "Popen", start)
    started = time.monotonic()
    tracemalloc.start()
    try:
        with pytest.raises(reader_sandbox.ReaderOutputLimit, match=stream):
            reader_sandbox.sandbox_exec(command, [], [], {}, timeout=10)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert time.monotonic() - started < 5
    assert peak < 8 * 1024 * 1024  # 64 MiB emitted; only pipe budgets retained.
    assert len(children) == 1 and children[0].returncode not in (None, 0)
    if os.name != "nt":
        with pytest.raises(ChildProcessError):
            os.waitpid(children[0].pid, os.WNOHANG)


def test_parent_timeout_kills_and_reaps_child(monkeypatch):
    command = [sys.executable, "-I", "-B", "-c", "import time; time.sleep(30)"]
    monkeypatch.setattr(reader_sandbox, "sandbox_argv", lambda *args: command)
    original = subprocess.Popen
    children = []

    def start(*args, **kwargs):
        child = original(*args, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(reader_sandbox.subprocess, "Popen", start)
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        reader_sandbox.sandbox_exec(command, [], [], {}, timeout=0.2)
    assert time.monotonic() - started < 5
    assert children[0].returncode not in (None, 0)
    if os.name != "nt":
        with pytest.raises(ChildProcessError):
            os.waitpid(children[0].pid, os.WNOHANG)


def test_parent_accepts_exact_pipe_budgets(monkeypatch):
    script = f"""import os
for fd, remaining in [(1, {reader_sandbox.MAX_OUTPUT}), (2, {reader_sandbox.MAX_STDERR})]:
    while remaining:
        remaining -= os.write(fd, b'x' * min(remaining, 4096))
"""
    command = [sys.executable, "-I", "-B", "-c",
               script]
    monkeypatch.setattr(reader_sandbox, "sandbox_argv", lambda *args: command)
    result = reader_sandbox.sandbox_exec(command, [], [], {})
    assert result.returncode == 0
    assert len(result.stdout) == reader_sandbox.MAX_OUTPUT
    assert len(result.stderr) == reader_sandbox.MAX_STDERR


@pytest.mark.parametrize("code,stdout,phrase", [
    (7, b'{"place":"accepted"}', "sandbox exit 7"),
    (-9, b'{"place":"accepted"}', "sandbox exit -9"),
    (0, b'{"place":"\xff"}', "invalid UTF-8"),
    (0, b'{"place":"\xe2\x9c\x93"}', None),
])
def test_parent_requires_success_and_strict_utf8(monkeypatch, code, stdout, phrase):
    monkeypatch.setattr(reader_sandbox, "status", lambda: {"sandboxed": True, "python": sys.executable})
    monkeypatch.setattr(reader_sandbox, "bind_targets", lambda *args: ([], []))
    monkeypatch.setattr(reader_sandbox, "sandbox_exec", lambda *args: subprocess.CompletedProcess([], code, stdout, b""))
    monkeypatch.setattr(reader_sandbox, "_in_process", lambda *args: pytest.fail("unexpected fallback"))
    card = reader_sandbox._read_card("undertale", None, None)
    if phrase:
        assert phrase in card["error"] and "place" not in card
    else:
        assert card["place"] == "✓"


@pytest.mark.parametrize("stdout", [b"", b" \n", b'{"place":"accepted"}'])
def test_child_bwrap_stderr_never_triggers_host_fallback(monkeypatch, stdout):
    command = [sys.executable, "-I", "-B", "-c",
               f'import os; os.write(1, {stdout!r}); os.write(2, b"bwrap: reader-controlled failure"); os._exit(7)']
    monkeypatch.setattr(reader_sandbox, "status", lambda: {"sandboxed": True, "python": sys.executable})
    monkeypatch.setattr(reader_sandbox, "bind_targets", lambda *args: ([], []))
    monkeypatch.setattr(reader_sandbox, "sandbox_argv", lambda *args: command)
    with mock.patch.object(reader_sandbox, "disable") as disable, \
            mock.patch.object(reader_sandbox, "_in_process") as fallback:
        card = reader_sandbox._read_card("undertale", None, None)
        disable.assert_not_called()
        fallback.assert_not_called()
    assert card == {"error": "sandbox exit 7: bwrap: reader-controlled failure"}


@pytest.mark.parametrize("failure", [1, subprocess.TimeoutExpired(["bwrap"], 5), OSError("unavailable")])
def test_trusted_probe_failure_allows_fallback_before_reader_launch(monkeypatch, failure):
    monkeypatch.setattr(reader_sandbox, "_state", dict(
        checked=False, bwrap=None, python=None, reason=None, fallbacks=0))
    monkeypatch.setattr(reader_sandbox, "_find_tools", lambda: ("bwrap", "python3", None))
    with mock.patch.object(reader_sandbox.subprocess, "run") as probe, \
            mock.patch.object(reader_sandbox, "sandbox_exec") as execute, \
            mock.patch.object(reader_sandbox, "_in_process", return_value={"place": "host"}) as fallback:
        if isinstance(failure, int):
            probe.return_value = subprocess.CompletedProcess([], failure)
        else:
            probe.side_effect = failure
        assert reader_sandbox._read_card("undertale", None, None) == {"place": "host"}
        sandbox = reader_sandbox.status()
        assert not sandbox["sandboxed"] and "runtime probe" in sandbox["reason"]
        execute.assert_not_called()
        fallback.assert_called_once_with("undertale")
        probe.assert_called_once_with(
            ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/", "/", "--", "/bin/true"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=reader_sandbox._clean_child_env(), timeout=5)


def test_trusted_probe_success_is_cached_before_reader_launch(monkeypatch):
    monkeypatch.setattr(reader_sandbox, "_state", dict(
        checked=False, bwrap=None, python=None, reason=None, fallbacks=0))
    monkeypatch.setattr(reader_sandbox, "_find_tools", lambda: ("bwrap", "python3", None))
    monkeypatch.setattr(reader_sandbox, "bind_targets", lambda *args: ([], []))
    events = []

    def probe(*args, **kwargs):
        events.append("probe")
        return subprocess.CompletedProcess([], 0)

    def execute(*args):
        events.append("reader")
        return subprocess.CompletedProcess([], 0, b'{"place":"sandbox"}', b"")

    monkeypatch.setattr(reader_sandbox.subprocess, "run", probe)
    monkeypatch.setattr(reader_sandbox, "sandbox_exec", execute)
    monkeypatch.setattr(reader_sandbox, "_in_process", lambda *args: pytest.fail("unexpected fallback"))
    for _ in range(2):
        assert reader_sandbox._read_card("undertale", None, None)["place"] == "sandbox"
    assert events == ["probe", "reader", "reader"]


def test_missing_sandbox_tools_use_fallback_without_probe(monkeypatch):
    monkeypatch.setattr(reader_sandbox, "_state", dict(
        checked=False, bwrap=None, python=None, reason=None, fallbacks=0))
    monkeypatch.setattr(reader_sandbox, "_find_tools", lambda: (None, None, "bwrap not installed"))
    with mock.patch.object(reader_sandbox.subprocess, "run") as probe, \
            mock.patch.object(reader_sandbox, "sandbox_exec") as execute, \
            mock.patch.object(reader_sandbox, "_in_process", return_value={"place": "host"}) as fallback:
        assert reader_sandbox._read_card("undertale", None, None) == {"place": "host"}
        assert reader_sandbox.status()["reason"] == "bwrap not installed"
        probe.assert_not_called()
        execute.assert_not_called()
        fallback.assert_called_once_with("undertale")


def test_sandbox_oserror_never_triggers_host_fallback(monkeypatch):
    monkeypatch.setattr(reader_sandbox, "status", lambda: {"sandboxed": True, "python": sys.executable})
    monkeypatch.setattr(reader_sandbox, "bind_targets", lambda *args: ([], []))
    with mock.patch.object(reader_sandbox, "sandbox_exec", side_effect=OSError("pipe failed")), \
            mock.patch.object(reader_sandbox, "disable") as disable, \
            mock.patch.object(reader_sandbox, "_in_process") as fallback:
        assert reader_sandbox._read_card("undertale", None, None) == {"error": "sandbox execution failed: OSError"}
        disable.assert_not_called()
        fallback.assert_not_called()


def test_output_overflow_is_reader_error_without_fallback(monkeypatch):
    monkeypatch.setattr(reader_sandbox, "status", lambda: {"sandboxed": True, "python": sys.executable})
    monkeypatch.setattr(reader_sandbox, "bind_targets", lambda *args: ([], []))

    def fail(*args):
        raise reader_sandbox.ReaderOutputLimit("reader stderr exceeds the sandbox limit")

    monkeypatch.setattr(reader_sandbox, "sandbox_exec", fail)
    monkeypatch.setattr(reader_sandbox, "_in_process", lambda *args: pytest.fail("unexpected fallback"))
    assert "stderr" in reader_sandbox._read_card("undertale", None, None)["error"]


def test_runner_discards_import_and_read_prints(tmp_path):
    shutil.copy2(reader_sandbox.RUNNER, tmp_path)
    readers = tmp_path / "ddsaves"
    readers.mkdir()
    (readers / "synthetic.py").write_text(
        'import sys\nprint("import noise")\nprint("import error", file=sys.stderr)\n'
        'def read(path):\n print("x" * (4*1024*1024))\n print("e" * (4*1024*1024), file=sys.stderr)\n return {"place":"ok"}\n',
        encoding="utf-8")
    result = subprocess.run([sys.executable, "-I", "-B", str(tmp_path / reader_sandbox.RUNNER.name), "synthetic"],
                            capture_output=True, timeout=10)
    assert result.returncode == 0 and result.stderr == b""
    assert json.loads(result.stdout) == {"place": "ok"}


@pytest.mark.parametrize("linked", ["steamuser", "prefix-parent", "userdata", "game", "vdf", "vdf-parent"])
def test_mount_sources_reject_links_and_linked_ancestors(tmp_path, monkeypatch, linked):
    common = reader_sandbox._common
    home = tmp_path / "home"
    steam = home / ".local/share/Steam"
    user = steam / "steamapps/compatdata/413150/pfx/drive_c/users/steamuser"
    cloud = steam / "userdata/12345/413150"
    game = steam / "steamapps/common/Probe"
    vdf = steam / "config/libraryfolders.vdf"
    for path in (user, cloud, game, vdf.parent):
        path.mkdir(parents=True)
    vdf.write_text('"libraryfolders" {}', encoding="utf-8")
    (steam / "steamapps/appmanifest_413150.acf").write_text('"installdir" "Probe"', encoding="utf-8")
    targets = {"steamuser": user, "prefix-parent": user.parents[3], "userdata": cloud,
               "game": game, "vdf": vdf, "vdf-parent": vdf.parent}
    link = targets[linked]
    outside = tmp_path / "unrelated"
    outside.mkdir()
    (outside / "private-marker").write_text("private", encoding="utf-8")
    if link.is_dir():
        shutil.copytree(link, outside, dirs_exist_ok=True)
        shutil.rmtree(link)
    else:
        shutil.copyfile(link, outside / link.name)
        link.unlink()
    try:
        link.symlink_to(outside if linked != "vdf" else outside / link.name,
                        target_is_directory=linked != "vdf")
    except OSError as error:
        pytest.skip(f"symlinks unavailable: {error}")
    monkeypatch.setattr(common, "deck_home", lambda: home)
    monkeypatch.setattr(common, "steam_roots", lambda: [steam])
    monkeypatch.setattr(common, "steam_libraries", lambda: [steam])
    monkeypatch.setattr(common, "steam_userdata", lambda appid: [cloud])
    monkeypatch.setattr(common, "current_places", lambda: None)
    monkeypatch.setattr(reader_sandbox, "_state", {"checked": True, "bwrap": "bwrap"})
    unsafe = {"steamuser": user, "prefix-parent": user, "userdata": cloud,
              "game": game, "vdf": vdf, "vdf-parent": vdf}[linked]
    assert common.is_unsafe_path(unsafe)
    dirs, files = reader_sandbox.bind_targets([413150])
    assert dirs == [path for path in (user, cloud, game) if path != unsafe]
    assert files == ([] if unsafe == vdf else [vdf])
    # Bypass collection as well: argv must independently reject unsafe inputs.
    argv = reader_sandbox.sandbox_argv(["test"], [user, cloud, game], [vdf], {})
    mounts = [argv[i + 1] for i, word in enumerate(argv) if word == "--ro-bind-try"]
    assert str(unsafe) not in mounts
    assert str(outside) not in mounts
    for path in (*dirs, *files):
        assert str(path) in mounts


@pytest.mark.parametrize("anchor", ["home", "steam", "xdg"])
def test_mount_sources_allow_linked_trusted_anchors(tmp_path, monkeypatch, anchor):
    common = reader_sandbox._common
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(real, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"symlinks unavailable: {error}")
    home = alias if anchor == "home" else tmp_path / "home"
    steam = alias if anchor == "steam" else home / ".local/share/Steam"
    user = steam / "steamapps/compatdata/413150/pfx/drive_c/users/steamuser"
    user.mkdir(parents=True)
    config = alias if anchor == "xdg" else home / ".config"
    native = config / "StardewValley/Saves"
    native.mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setattr(common, "deck_home", lambda: home)
    monkeypatch.setattr(common, "steam_roots", lambda: [steam])
    monkeypatch.setattr(common, "steam_libraries", lambda: [steam])
    monkeypatch.setattr(common, "steam_userdata", lambda appid: [])
    monkeypatch.setattr(common, "current_places", lambda: None)
    monkeypatch.setattr(reader_sandbox, "_state", {"checked": True, "bwrap": "bwrap"})
    dirs, files = reader_sandbox.bind_targets([413150], "stardew_valley")
    assert dirs == [native.resolve(), user.resolve()]
    argv = reader_sandbox.sandbox_argv(["test"], dirs, files, {})
    for path in dirs:
        assert argv[argv.index(str(path)) - 1] == "--ro-bind-try"


@pytest.mark.parametrize("source", ["native", "own-folder"])
def test_native_and_nonsteam_mount_sources_reject_links(tmp_path, monkeypatch, source):
    common = reader_sandbox._common
    unsafe = tmp_path / ".config/UNDERTALE"
    valid = tmp_path / ".local/share/UNDERTALE"
    outside = tmp_path / "private"
    unsafe.parent.mkdir()
    valid.mkdir(parents=True)
    outside.mkdir()
    try:
        unsafe.symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"symlinks unavailable: {error}")
    places = {"folders": [str(unsafe), str(valid)]} if source == "own-folder" else None
    monkeypatch.setattr(common, "deck_home", lambda: tmp_path)
    monkeypatch.setattr(common, "steam_roots", lambda: [])
    monkeypatch.setattr(common, "steam_libraries", lambda: [])
    monkeypatch.setattr(common, "current_places", lambda: places)
    monkeypatch.setattr(reader_sandbox, "_state", {"checked": True, "bwrap": "bwrap"})
    dirs, files = reader_sandbox.bind_targets([], "undertale" if source == "native" else None)
    assert dirs == [valid] and files == []
    argv = reader_sandbox.sandbox_argv(["test"], [unsafe, valid], [], {})
    assert str(unsafe) not in argv and str(outside) not in argv
    assert argv[argv.index(str(valid)) - 1] == "--ro-bind-try"


class StaticTests(unittest.TestCase):
    def test_reader_appids_parsed_without_import(self):
        self.assertEqual(reader_sandbox.reader_appids("hollow_knight"), [367520])
        self.assertEqual(reader_sandbox.reader_appids("silent_hill_2"), [2124490])   # declared in its sibling too
        self.assertEqual(reader_sandbox.reader_appids("no_such_reader"), [])
        self.assertEqual(reader_sandbox.reader_appids("../etc"), [])

    def test_validate_card_caps_and_drops(self):
        raw = {"place": "x" * 10000, "facts": [{"id": "day", "value": 5, "extra": 1}, "junk"], "proven": ["day", 3],
               "progress": {"deep": {"a": {"b": {"c": {"d": {"e": {"f": {"g": 1}}}}}}}, "n": float("inf")},
               "observed_at": "nope", "unknown_key": 1}
        card = reader_sandbox.validate_card(raw)
        self.assertEqual(len(card["place"]), reader_sandbox.MAX_STRING)
        self.assertEqual(card["facts"], [{"id": "day", "value": "5"}])
        self.assertEqual(card["proven"], ["day"])
        self.assertIsNone(card["observed_at"])
        self.assertNotIn("unknown_key", card)
        self.assertIsNone(card["progress"]["n"])
        self.assertIsNone(reader_sandbox.validate_card(["not", "a", "dict"]))

    def test_validate_card_preserves_four_shipped_rich_fact_shapes(self):
        facts = [
            {"id": "gow_favors", "groups": [{"kind": "fav", "label": "Favors", "people": [
                {"key": "fav:nornir", "name": "Nornir", "value": "0/10", "done": 0, "total": 10},
            ]}]},
            {"id": "pocket", "groups": [
                {"kind": "ach", "label": "Left this episode", "people": [
                    {"key": "EP1", "name": "The First Day", "ach_key": "EP1"},
                ]},
                {"kind": "items", "label": "In pocket", "people": [
                    {"key": "item:1", "name": "Key", "icon_rel": "ddsaves/data/sally_face_icons/key.png"},
                ]},
            ]},
            {"id": "condition", "groups": [{"kind": "fav", "label": "Arsenal", "wide": True, "people": [
                {"key": "Handgun", "name": "Handgun", "value": "4+2", "done": 6,
                 "icon_rel": "ddsaves/data/silent_hill_2_icons/Handgun.png"},
            ]}]},
            {"id": "alive", "icon": "heart", "label": "Alive", "value": "1 / 2", "cls": "survivors",
             "people": [{"key": "Sam", "name": "Sam", "alive": True, "icon": "img:icons/sam.png", "cls": "lead"},
                        {"key": "Josh", "name": "Josh", "alive": False}]},
        ]
        self.assertEqual(reader_sandbox.validate_card({"facts": facts})["facts"], facts)

    def test_validate_card_accepts_safe_icon_names(self):
        names = ["heart", "check-circle", "constructor", "toString", "__proto__", "not an icon"]
        facts = [{"id": str(i), "icon": name} for i, name in enumerate(names)]
        clean = reader_sandbox.validate_card({"facts": facts})["facts"]
        self.assertEqual([fact.get("icon") for fact in clean],
                         ["heart", "check-circle", None, None, None, None])

    def test_validate_card_strips_invalid_rich_fields_and_bounds_lists(self):
        long = "x" * 10000
        person = {"key": "item:1", "name": long, "icon": "img:icons/../canary.png",
                  "icon_rel": "ddsaves/data/../canary.png", "ach_key": [], "value": {},
                  "cls": False, "alive": "true", "done": True, "total": 10 ** 30, "extra": 1}
        group = {"kind": "items", "label": long, "wide": 1, "people": ["invalid", person], "extra": 1}
        raw = {"facts": [{"id": "panel", "label": {}, "value": [], "cls": long, "groups": [group, 3],
                          "people": "invalid", "extra": 1}]}
        capped = long[:reader_sandbox.MAX_STRING]
        self.assertEqual(reader_sandbox.validate_card(raw)["facts"], [
            {"id": "panel", "cls": capped, "groups": [
                {"kind": "items", "label": capped, "people": [{"key": "item:1", "name": capped}]},
            ]},
        ])
        oversized = {"people": [person] * 1000, "groups": [{"people": [person] * 1000}] * 100}
        bounded = reader_sandbox.validate_card({"facts": [oversized]})["facts"][0]
        self.assertLess(len(bounded["people"]), 1000)
        self.assertLess(len(bounded["groups"]), 100)
        self.assertEqual(len(bounded["groups"][0]["people"]), len(bounded["people"]))
        self.assertEqual(reader_sandbox.validate_card({"facts": 1})["facts"], [])
        self.assertEqual(reader_sandbox.validate_card({"facts": [
            {"id": "ordinary", "value": "7", "groups": [None, {}]},
        ]})["facts"], [{"id": "ordinary", "value": "7"}])

    def test_native_dirs_are_bound_for_the_shipped_readers(self):
        expected = {
            "sally_face": [".config/unity3d/Steve Gabry/Sally Face"],
            "undertale": [".config/UNDERTALE", ".local/share/UNDERTALE"],
            "slay_the_spire": [".config/SlayTheSpire"],
            "fran_bow": [".config/unity3d/Killmonday Games AB/Fran Bow"],
        }
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with mock.patch.object(reader_sandbox._common, "deck_home", return_value=home), \
                    mock.patch.object(reader_sandbox._common, "steam_roots", return_value=[]):
                for slug, names in expected.items():
                    with self.subTest(slug=slug):
                        paths = [home / name for name in names]
                        for path in paths:
                            path.mkdir(parents=True)
                        dirs, files = reader_sandbox.bind_targets([], slug)
                        self.assertEqual(dirs, paths)
                        self.assertEqual(files, [])
                        argv = reader_sandbox.sandbox_argv(["test"], dirs, files, {})
                        for path in paths:
                            self.assertEqual(argv[argv.index(str(path)) - 1], "--ro-bind-try")
        self.assertEqual(reader_sandbox.reader_appids("slay_the_spire"), [646570])

    def test_native_dirs_only_allow_bounded_literal_paths_beneath_home(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            valid = [f".config/game{i}" for i in range(100)]
            overdeep = ".config/" + "deep/" * 10 + "game"
            for name in [*valid, overdeep]:
                (home / name).mkdir(parents=True)
            modules = root / "modules"
            (modules / "ddsaves").mkdir(parents=True)
            reader = modules / "ddsaves/test_native.py"
            bad = ["/absolute", "../modules", ".config/../.config/game0", "D:relative",
                   "D:/absolute", r".config\game0", ".config//game0", ".config/./game0",
                   ".config/game0/", "", ".", 123, ".config/missing", overdeep,
                   "$XDG_CONFIG_HOME", "$XDG_DATA_HOME/", "$XDG_CONFIG_HOME/../modules",
                   "$XDG_DATA_HOME/../.config/game0"]
            with mock.patch.object(reader_sandbox, "PY_MODULES", modules), \
                    mock.patch.object(reader_sandbox._common, "deck_home", return_value=home):
                batch = reader_sandbox.MAX_NATIVE_DIRS - 1
                for start in range(0, len(bad), batch):
                    declaration = [*bad[start:start + batch], valid[0]]
                    reader.write_text(f"NATIVE_DIRS = {declaration!r}\n", encoding="utf-8")
                    self.assertEqual(reader_sandbox.reader_native_dirs("test_native"), [home / valid[0]])
                reader.write_text('NATIVE_DIRS = [str(".config/game0")]\n', encoding="utf-8")
                self.assertEqual(reader_sandbox.reader_native_dirs("test_native"), [])
                reader.write_text(f"NATIVE_DIRS = {valid!r}\n", encoding="utf-8")
                self.assertEqual(reader_sandbox.reader_native_dirs("test_native"),
                                 [home / name for name in valid[:reader_sandbox.MAX_NATIVE_DIRS]])

    def test_custom_xdg_binds_only_game_subdirectory_and_forwards_environment(self):
        for slug, variable, subdir in (
            ('stardew_valley', 'XDG_CONFIG_HOME', 'StardewValley/Saves'),
            ('celeste', 'XDG_DATA_HOME', 'Celeste/Saves'),
        ):
            with self.subTest(slug=slug), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                home = root / 'home'
                home.mkdir()
                config, data = root / 'custom-config', root / 'custom-data'
                env = {'XDG_CONFIG_HOME': str(config), 'XDG_DATA_HOME': str(data)}
                anchor = Path(env[variable])
                target = anchor / subdir
                target.mkdir(parents=True)
                (anchor / 'private-sibling').mkdir()
                with mock.patch.dict(os.environ, env, clear=True), \
                        mock.patch.object(reader_sandbox._common, 'deck_home', return_value=home), \
                        mock.patch.object(reader_sandbox._common, 'steam_roots', return_value=[]), \
                        mock.patch.object(reader_sandbox._common, 'steam_libraries', return_value=[]), \
                        mock.patch.object(reader_sandbox._common, 'other_accounts', return_value=frozenset()), \
                        mock.patch.object(reader_sandbox, '_state', dict(
                            checked=True, bwrap='bwrap', python='python3', reason=None, fallbacks=0)), \
                        mock.patch.object(reader_sandbox, 'sandbox_exec', return_value=mock.Mock(
                            stdout=b'{}', returncode=0)) as execute:
                    self.assertEqual(reader_sandbox.reader_native_dirs(slug), [target])
                    reader_sandbox.read_card(slug)
                    args = execute.call_args.args
                    self.assertEqual(args[1], [target])
                    self.assertEqual(args[3]['XDG_CONFIG_HOME'], str(config))
                    self.assertEqual(args[3]['XDG_DATA_HOME'], str(data))
                    argv = reader_sandbox.sandbox_argv(*args)
                    self.assertIn(str(target), argv)
                    self.assertNotIn(str(anchor / 'private-sibling'), argv)
                    mounts = [argv[i + 1] for i, word in enumerate(argv) if word.startswith('--ro-bind')]
                    self.assertNotIn(str(anchor), mounts)
                    self.assertNotIn(str(home), mounts)

    def test_xdg_native_dirs_reject_links_below_anchor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            anchor, outside = root / 'config', root / 'outside'
            anchor.mkdir()
            (outside / 'Saves').mkdir(parents=True)
            try:
                (anchor / 'StardewValley').symlink_to(outside, target_is_directory=True)
            except OSError as error:
                self.skipTest(f'directory symlinks unavailable: {error}')
            with mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': str(anchor)}):
                self.assertEqual(reader_sandbox.reader_native_dirs('stardew_valley'), [])

    def test_native_dirs_reject_symlink_leaves_and_parents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            (home / ".config/real").mkdir(parents=True)
            (root / "outside/game").mkdir(parents=True)
            try:
                (home / ".config/link").symlink_to(home / ".config/real", target_is_directory=True)
                (home / "alias").symlink_to(root / "outside", target_is_directory=True)
            except OSError as error:
                self.skipTest(f"directory symlinks unavailable: {error}")
            reader = root / "native.py"
            reader.write_text('NATIVE_DIRS = [".config/link", "alias/game", ".config/real"]\n', encoding="utf-8")
            with mock.patch.object(reader_sandbox, "_module_file", return_value=reader), \
                    mock.patch.object(reader_sandbox._common, "deck_home", return_value=home):
                self.assertEqual(reader_sandbox.reader_native_dirs("test_native"), [home / ".config/real"])

    def test_read_card_passes_native_targets_to_sandbox(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / ".config/UNDERTALE"
            target.mkdir(parents=True)
            finished = mock.Mock(stdout=b"{}", returncode=0)
            with mock.patch.object(reader_sandbox, "_state", dict(
                    checked=True, bwrap="bwrap", python="python3", reason=None, fallbacks=0)), \
                    mock.patch.object(reader_sandbox._common, "deck_home", return_value=Path(directory)), \
                    mock.patch.object(reader_sandbox._common, "steam_libraries", return_value=[]), \
                    mock.patch.object(reader_sandbox._common, "steam_roots", return_value=[]), \
                    mock.patch.object(reader_sandbox, "sandbox_exec", return_value=finished) as execute:
                self.assertEqual(reader_sandbox.read_card("undertale")["facts"], [])
            self.assertIn(target, execute.call_args.args[1])

    def test_sandbox_exec_uses_clean_host_env_and_optional_mounts(self):
        env = {"LD_LIBRARY_PATH": "frozen/lib", "LD_LIBRARY_PATH_ORIG": "host/lib",
               "LD_PRELOAD": "frozen.so", "_PYI_APPLICATION_HOME_DIR": "frozen",
               "PYTHONHOME": "frozen", "PYTHONPATH": "frozen", "HOME": "/host-home",
               "CONTINUE_TEST": "keep"}
        save = Path("/transient/library/save")
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(reader_sandbox, "_state", {"checked": True, "bwrap": "bwrap"}), \
                mock.patch.object(reader_sandbox.subprocess, "Popen") as run:
            run.return_value.stdout.read.return_value = b""
            run.return_value.stderr.read.return_value = b""
            run.return_value.stdout.__enter__.return_value = run.return_value.stdout
            run.return_value.stderr.__enter__.return_value = run.return_value.stderr
            run.return_value.returncode = 0
            reader_sandbox.sandbox_exec(["python3"], [save], [], {"HOME": "/reader-home"})
            os.environ.pop("LD_LIBRARY_PATH_ORIG")
            reader_sandbox.sandbox_exec(["python3"], [], [], {})
        args, kwargs = run.call_args_list[0]
        cmd, = args
        self.assertEqual(cmd[cmd.index(str(save)) - 1], "--ro-bind-try")
        self.assertIn("--clearenv", cmd)
        self.assertEqual(cmd[cmd.index("--setenv") + 1:cmd.index("--setenv") + 3], ["HOME", "/reader-home"])
        host = kwargs["env"]
        self.assertEqual(host["LD_LIBRARY_PATH"], "host/lib")
        self.assertEqual(host["CONTINUE_TEST"], "keep")
        self.assertFalse((set(env) - {"LD_LIBRARY_PATH", "CONTINUE_TEST", "HOME"}) & host.keys())
        self.assertNotIn("LD_LIBRARY_PATH", run.call_args.kwargs["env"])

    def test_concurrent_first_reads_wait_for_sandbox_discovery(self):
        discovery_started = threading.Event()
        second_started = threading.Event()
        release_discovery = threading.Event()
        used_fallback = threading.Event()
        state = dict(checked=False, bwrap=None, python=None, reason=None, fallbacks=0)
        host = types.SimpleNamespace(name="posix", access=lambda path, mode: True, X_OK=os.X_OK, environ={})

        def which(program):
            if program == "bwrap":
                discovery_started.set()
                self.assertTrue(release_discovery.wait(timeout=5))
            return program

        def read_second():
            second_started.set()
            return reader_sandbox.read_card("undertale")

        child = subprocess.CompletedProcess([], 0, b'{"place":"sandbox"}', b"")
        with mock.patch.object(reader_sandbox, "_state", state), \
                mock.patch.object(reader_sandbox, "os", host), \
                mock.patch.object(reader_sandbox.shutil, "which", side_effect=which), \
                mock.patch.object(reader_sandbox.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                mock.patch.object(reader_sandbox, "bind_targets", return_value=([], [])), \
                mock.patch.object(reader_sandbox._common, "deck_home", return_value=Path(tempfile.gettempdir())), \
                mock.patch.object(reader_sandbox, "sandbox_exec", return_value=child), \
                mock.patch.object(reader_sandbox, "_in_process", side_effect=lambda slug: used_fallback.set()), \
                ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(reader_sandbox.read_card, "slay_the_spire")
            try:
                self.assertTrue(discovery_started.wait(timeout=5))
                second = executor.submit(read_second)
                self.assertTrue(second_started.wait(timeout=5))
                self.assertFalse(used_fallback.wait(timeout=0.2))
            finally:
                release_discovery.set()
            self.assertEqual(first.result(timeout=5)["place"], "sandbox")
            self.assertEqual(second.result(timeout=5)["place"], "sandbox")

    def test_disabling_sandbox_preserves_the_command_for_a_pending_read(self):
        state = dict(checked=True, bwrap="bwrap", python="python3", reason=None, fallbacks=0)
        with mock.patch.object(reader_sandbox, "_state", state):
            reader_sandbox.disable("fixture")
            self.assertFalse(reader_sandbox.status()["sandboxed"])
            self.assertIsNone(reader_sandbox.status()["bwrap"])
            self.assertEqual(reader_sandbox.sandbox_argv(["test"], [], [], {})[0], "bwrap")

    def test_bwrap_probe_checks_execution(self):
        status = {"sandboxed": True, "python": "python3"}
        with mock.patch.object(reader_sandbox, "status", return_value=status), \
                mock.patch.object(reader_sandbox, "sandbox_exec") as execute:
            execute.return_value.returncode = 1  # installed but unable to create the namespace
            self.assertFalse(_have_bwrap())
            execute.assert_called_once_with(["python3", "-I", "-B", "-c", "pass"], [], [], {}, timeout=5)
            execute.return_value.returncode = 0
            self.assertTrue(_have_bwrap())
            execute.side_effect = subprocess.TimeoutExpired(["bwrap"], 5)
            self.assertFalse(_have_bwrap())

    def test_runner_limits_utf8_card_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy2(reader_sandbox.RUNNER, root)
            readers = root / "ddsaves"
            readers.mkdir()
            reader = readers / "synthetic.py"
            command = [sys.executable, "-I", "-B", str(root / reader_sandbox.RUNNER.name), "synthetic"]
            reader.write_text('def read(path): return {"place": "✓"}\n', encoding="utf-8")
            result = subprocess.run(command, capture_output=True, check=True, timeout=5)
            self.assertEqual(json.loads(result.stdout), {"place": "✓"})
            reader.write_text('def read(path): return {"place": "✓" * 750000}\n', encoding="utf-8")
            result = subprocess.run(command, capture_output=True, check=True, timeout=5)
            self.assertEqual(json.loads(result.stdout), {"error": "reader output exceeds the sandbox limit"})

    def test_executor_reads_keep_each_cards_appid(self):
        import deck_saves
        sync = threading.Barrier(2)

        def read(data_dir):
            sync.wait(timeout=5)
            deck_saves._dd(data_dir)

        with mock.patch.dict(deck_saves.READERS, {391540: read, 646570: read}), \
                mock.patch.object(reader_sandbox, "read_card", return_value=None) as sandbox_read, \
                ThreadPoolExecutor(max_workers=2) as executor:
            undertale = executor.submit(deck_saves.read, 391540, "undertale")
            slay = executor.submit(deck_saves.read, 646570, "slay_the_spire")
            self.assertIsNone(undertale.result(timeout=10))
            self.assertIsNone(slay.result(timeout=10))
        sandbox_read.assert_has_calls([mock.call("undertale", 391540), mock.call("slay_the_spire", 646570)],
                                      any_order=True)

    def test_deck_home_prefers_valid_decky_home_and_rejects_unsafe_sudo_user(self):
        common = reader_sandbox._common
        deck = Path("/home/deck")
        decky_home = Path(tempfile.gettempdir()) / "native-steam-user"
        fallback = Path(tempfile.gettempdir()) / "fallback"
        sudo_home = Path("/home", "safe-user")
        env = {"DECKY_USER_HOME": str(decky_home), "SUDO_USER": "safe-user", "HOME": str(fallback)}
        dirs = {deck, decky_home, sudo_home, Path("/home", "../other"), Path("/home", "bad/user"),
                Path("/home", r"bad\user"), Path("/home", ".."), Path("/outside")}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(Path, "is_dir", autospec=True, side_effect=lambda p: p in dirs), \
                mock.patch.object(Path, "iterdir", return_value=iter(())):
            self.assertEqual(common.deck_home(), deck)
            dirs.remove(deck)
            self.assertEqual(common.deck_home(), decky_home)
            dirs.remove(decky_home)
            self.assertEqual(common.deck_home(), sudo_home)
            for name in ("../other", "bad/user", r"bad\user", "/outside", ".."):
                with self.subTest(name=name):
                    os.environ["SUDO_USER"] = name
                    self.assertEqual(common.deck_home(), fallback)

    def test_unknown_reader_is_none(self):
        self.assertIsNone(reader_sandbox.read_card("no_such_reader", 1))
        self.assertIsNone(reader_sandbox.read_card("../../etc/passwd", 1))


@unittest.skipUnless(HAVE_BWRAP, "bubblewrap user namespaces unavailable")
class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="continue-sandbox-"))
        self.home = self.tmp / "home"
        (self.home / ".local/share/Steam/steamapps").mkdir(parents=True)
        self.save_dir = self.home / ".local/share/Steam" / PROBE_SUB
        self.save_dir.mkdir(parents=True)
        (self.save_dir / "probe.json").write_text(json.dumps({"day": 42}), encoding="utf-8")
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh/canary").write_text("secret", encoding="utf-8")
        # a private py_modules copy with the probe reader, so no shipped game reader is needed
        modules = self.tmp / "py_modules"
        shutil.copytree(PY_MODULES / "ddsaves", modules / "ddsaves", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(PY_MODULES / "reader_sandbox_runner.py", modules / "reader_sandbox_runner.py")
        (modules / "ddsaves/sandbox_probe.py").write_text(PROBE_READER, encoding="utf-8")
        self._saved = (reader_sandbox.PY_MODULES, reader_sandbox.RUNNER, os.environ.get("CONTINUE_HOME"))
        reader_sandbox.PY_MODULES, reader_sandbox.RUNNER = modules, modules / "reader_sandbox_runner.py"
        os.environ["CONTINUE_HOME"] = str(self.home)
        import ddsaves._common as common
        common._LIBS = None   # library cache must not leak between homes

    def tearDown(self):
        reader_sandbox.PY_MODULES, reader_sandbox.RUNNER, old = self._saved
        if old is None:
            os.environ.pop("CONTINUE_HOME", None)
        else:
            os.environ["CONTINUE_HOME"] = old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_reader_runs_sandboxed_and_sees_only_its_save(self):
        card = reader_sandbox.read_card("sandbox_probe", PROBE_APPID)
        self.assertEqual(card["facts"][0]["value"], "42", card)
        self.assertIn("day", card["proven"])
        self.assertTrue(card["source_path"].endswith("probe.json"))
        self.assertEqual(reader_sandbox.status()["fallbacks"], 0)

    def test_reader_reads_native_save_when_an_optional_mount_is_missing(self):
        native = self.home / NATIVE_SUB
        native.mkdir(parents=True, exist_ok=True)
        (native / "native.json").write_text(json.dumps({"day": 43}), encoding="utf-8")
        dirs, files = reader_sandbox.bind_targets([PROBE_APPID], "sandbox_probe")
        with mock.patch.object(reader_sandbox, "bind_targets", return_value=(
                [self.home / "vanished", *dirs], files)):
            card = reader_sandbox.read_card("sandbox_probe", PROBE_APPID)
        self.assertEqual(card["facts"][0]["value"], "43", card)
        self.assertTrue(card["source_path"].endswith("native.json"))
        self.assertEqual(reader_sandbox.status()["fallbacks"], 0)

    def test_child_has_no_network_home_or_write_access(self):
        dirs, files = reader_sandbox.bind_targets([PROBE_APPID])
        probe = (
            "import os, socket, json\n"
            "r = {}\n"
            "r['home'] = sorted(os.listdir(os.environ['HOME']))\n"
            "r['canary'] = os.path.exists(os.path.join(os.environ['HOME'], '.ssh', 'canary'))\n"
            "try:\n socket.create_connection(('1.1.1.1', 53), timeout=1); r['net'] = 'open'\n"
            "except OSError: r['net'] = 'blocked'\n"
            "p = os.path.join(os.environ['HOME'], '.local/share/Steam/%s/x')\n"
            "try:\n open(p, 'w'); r['write'] = 'allowed'\n"
            "except OSError: r['write'] = 'blocked'\n"
            "r['root'] = sorted(os.listdir('/'))\n"
            "print(json.dumps(r))\n" % PROBE_SUB)
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin"}
        proc = reader_sandbox.sandbox_exec([reader_sandbox.status()["python"], "-I", "-c", probe], dirs, files, env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        self.assertEqual(r["home"], [".local"])          # only the bound Steam path exists, no .ssh
        self.assertFalse(r["canary"])
        self.assertEqual(r["net"], "blocked")
        self.assertEqual(r["write"], "blocked")
        self.assertFalse({"root", "var", "opt", "srv", "boot"} & set(r["root"]), r["root"])   # /etc exists only as the localtime mount point

    def test_custom_xdg_save_is_readable_without_sibling_access(self):
        for variable, slug in (('XDG_CONFIG_HOME', 'config_probe'), ('XDG_DATA_HOME', 'data_probe')):
            with self.subTest(variable=variable):
                anchor = self.tmp / variable.lower()
                save_dir = anchor / 'Game/Saves'
                save_dir.mkdir(parents=True)
                (save_dir / 'value').write_text('42')
                (anchor / 'private-sibling').write_text('secret')
                code = f'''
from ddsaves._common import native_save_dir
NATIVE_DIRS = ["${variable}/Game/Saves"]
def read(path=None):
    target = native_save_dir(NATIVE_DIRS[0])
    try:
        (target / 'write-test').write_text('forbidden')
        writable = True
    except OSError:
        writable = False
    return {{'progress': {{'value': (target / 'value').read_text(),
                         'sibling': (target.parent.parent / 'private-sibling').exists(),
                         'writable': writable}}}}
'''
                (reader_sandbox.PY_MODULES / 'ddsaves' / (slug + '.py')).write_text(code, encoding='utf-8')
                with mock.patch.dict(os.environ, {variable: str(anchor)}):
                    card = reader_sandbox.read_card(slug)
                self.assertEqual(card['progress'], {'value': '42', 'sibling': False, 'writable': False}, card)
                self.assertEqual(reader_sandbox.status()['fallbacks'], 0)

    def test_reader_error_is_reported_not_raised(self):
        (self.save_dir / "probe.json").write_text("{not json", encoding="utf-8")
        card = reader_sandbox.read_card("sandbox_probe", PROBE_APPID)
        self.assertEqual(card["facts"], [])
        self.assertIsNone(card["place"])


if __name__ == "__main__":
    unittest.main()
