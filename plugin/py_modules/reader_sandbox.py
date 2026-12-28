"""Run a ddsaves reader in a bubblewrap sandbox (Linux), in-process fallback elsewhere.

Readers are plain Python modules; in-process they can do whatever the backend user can.
Here each read() runs in a short-lived child that sees only:

- /usr (read-only) for the system Python,
- plugin/py_modules (read-only) for the reader code and its tables,
- the save locations this reader may legitimately use (read-only): Proton prefixes, Steam
  userdata and the game's install folder for its appid(s), or the own prefix and folder of
  a copy that is not from Steam, declared native save directories, plus libraryfolders.vdf,
- an empty tmpfs /tmp, no network, no other home content, no write access to any of the above.

The child prints one JSON card; this module validates its shape and size before it is used.
If bwrap or a system Python is missing, or a trusted runtime probe cannot create namespaces,
the reader runs in-process exactly as before and status() says why. Once a reader is launched,
any execution failure returns an error without rerunning it in-process.
"""
from __future__ import annotations
import ast
import importlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ddsaves import _common
from reader_sandbox_runner import MAX_OUTPUT
from standalone_media import _clean_child_env

PY_MODULES = Path(__file__).resolve().parent
RUNNER = PY_MODULES / "reader_sandbox_runner.py"
SLUG = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
APPID_NAME = re.compile(r"^APPIDS?(?:_[A-Z0-9]+)?$")
ICON_NAME = re.compile(r"[a-z][a-z0-9_-]*")
MAX_STRING = 4096
MAX_DEPTH = 6
MAX_FACTS = 64
MAX_GROUPS = 16
MAX_PEOPLE = 128
MAX_NATIVE_DIRS = 16
MAX_NATIVE_DEPTH = 8
MAX_NATIVE_PATH = 512
TIMEOUT = 10.0
MAX_STDERR = 64 * 1024
_PIPE_CHUNK = 64 * 1024


class ReaderOutputLimit(ValueError):
    """A child exceeded one of the parent's bounded protocol pipes."""

_state: Dict[str, Any] = {"checked": False, "bwrap": None, "python": None, "reason": None, "fallbacks": 0}
_state_lock = threading.Lock()


def _find_tools() -> Tuple[Optional[str], Optional[str], Optional[str]]:
    if os.name == "nt":
        return None, None, "windows: no bubblewrap"
    bwrap = shutil.which("bwrap") or ("/usr/bin/bwrap" if os.access("/usr/bin/bwrap", os.X_OK) else None)
    if not bwrap:
        return None, None, "bwrap not installed"
    python = next((p for p in ("/usr/bin/python3", shutil.which("python3")) if p and os.access(p, os.X_OK)), None)
    if not python:
        return None, None, "no system python3 for the sandbox"
    return bwrap, python, None


def _probe() -> None:
    with _state_lock:
        if not _state["checked"]:
            bwrap, python, reason = _find_tools()
            if bwrap and python:
                # Only trusted code runs here. Reader stderr cannot establish
                # whether namespaces are available or authorize host fallback.
                command = [bwrap, "--unshare-all", "--die-with-parent", "--new-session",
                           "--ro-bind", "/", "/", "--", "/bin/true"]
                try:
                    probe = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL, env=_clean_child_env(), timeout=5)
                    if probe.returncode != 0:
                        reason = f"bwrap runtime probe exit {probe.returncode}"
                except (OSError, subprocess.TimeoutExpired) as error:
                    reason = f"bwrap runtime probe failed: {type(error).__name__}"
                if reason:
                    bwrap = None
            _state.update(checked=True, bwrap=bwrap, python=python, reason=reason)


def status() -> Dict[str, Any]:
    _probe()
    with _state_lock:
        bwrap = None if _state["fallbacks"] else _state["bwrap"]
        return {"sandboxed": bool(bwrap), "bwrap": bwrap, "python": _state["python"],
                "reason": _state["reason"], "fallbacks": _state["fallbacks"]}


def disable(reason: str) -> None:
    """Fall back to in-process reads from now on (sandbox start failure)."""
    _probe()
    with _state_lock:
        # Keep the executable path for reads already preparing a sandbox command.
        _state["reason"] = reason
        _state["fallbacks"] += 1


def _module_file(slug: str) -> Optional[Path]:
    if not SLUG.fullmatch(slug):
        return None
    path = PY_MODULES / "ddsaves" / f"{slug}.py"
    return path if path.is_file() else None


def _assignments(path: Path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError, ValueError):
        return
    yield from (node for node in tree.body if isinstance(node, ast.Assign))


def reader_appids(slug: str) -> List[int]:
    """APPID constants declared by the reader and its sibling `_<slug>_reader.py`, parsed without importing."""
    if not SLUG.fullmatch(slug):
        return []
    out: List[int] = []
    files = [PY_MODULES / "ddsaves" / name for name in (f"{slug}.py", f"_{slug}_reader.py")]
    for path in files:
        for node in _assignments(path):
            names = [t.id for t in node.targets if isinstance(t, ast.Name) and APPID_NAME.match(t.id)]
            if not names:
                continue
            values = node.value.elts if isinstance(node.value, (ast.List, ast.Tuple, ast.Set)) else [node.value]
            for v in values:
                if isinstance(v, ast.Constant) and isinstance(v.value, int) and not isinstance(v.value, bool) and 0 < v.value < 2 ** 32:
                    out.append(v.value)
    return sorted(set(out))


def reader_native_dirs(slug: str) -> List[Path]:
    """Resolve literal NATIVE_DIRS below home or an explicitly named XDG anchor."""
    module = _module_file(slug)
    if module is None:
        return []
    declaration = None
    for node in _assignments(module):
        if any(isinstance(target, ast.Name) and target.id == "NATIVE_DIRS" for target in node.targets):
            declaration = node.value
    if not isinstance(declaration, (ast.List, ast.Tuple)):
        return []

    dirs = []
    for value in declaration.elts[:MAX_NATIVE_DIRS]:
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            continue
        relative = value.value
        if len(relative) > MAX_NATIVE_PATH or re.search(r"[:\\\x00-\x1f\x7f]", relative):
            continue
        home, relative = _common.native_save_anchor(relative)
        if not home.is_absolute():
            continue
        parts = relative.split("/")
        if len(parts) > MAX_NATIVE_DEPTH or any(part in ("", ".", "..") for part in parts):
            continue
        target = home.joinpath(*parts)
        try:
            resolved_home = home.resolve(strict=True)
            if any(home.joinpath(*parts[:i]).is_symlink() for i in range(1, len(parts) + 1)):
                continue
            canonical = resolved_home.joinpath(*parts)
            if target.is_dir() and target.resolve(strict=True) == canonical and not _common.is_unsafe_path(canonical):
                dirs.append(canonical)
        except (OSError, RuntimeError):
            continue
    return dirs


def _installdir(appid: int) -> Optional[str]:
    for lib in _common.steam_libraries():
        manifest = lib / "steamapps" / f"appmanifest_{appid}.acf"
        try:
            text = manifest.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r'"installdir"\s+"([^"\n]+)"', text)
        if m:
            return m.group(1)
    return None


def _safe_mount_targets(paths) -> List[Path]:
    """Resolve trusted anchors only; never resolve away links below them."""
    if not paths:
        return []
    anchors = [_common.deck_home(), _common.xdg_base("XDG_DATA_HOME"), _common.xdg_base("XDG_CONFIG_HOME"),
               *_common.steam_roots(), *_common.steam_libraries()]
    roots = []
    for anchor in anchors:
        try:
            roots.append((anchor, anchor.resolve()))
        except (OSError, RuntimeError):
            continue
    roots.sort(key=lambda pair: len(pair[0].parts), reverse=True)
    safe = []
    for path in paths:
        target = Path(path)
        if ".." in target.parts or "\x00" in str(target):
            continue
        for anchor, canonical in roots:
            try:
                tail = target.relative_to(anchor)
            except ValueError:
                continue
            target = canonical / tail
            break
        if not _common.is_unsafe_path(target):
            safe.append(target)
    return _common._uniq(safe)


def bind_targets(appids: List[int], slug: Optional[str] = None) -> Tuple[List[Path], List[Path]]:
    """Existing Steam paths and any native save directories declared by the reader."""
    dirs = reader_native_dirs(slug) if slug is not None else []
    dirs += [Path(p) for p in (_common.current_places() or {}).get("folders", [])]
    files: List[Path] = []
    for appid in appids:
        try:
            dirs += [p for p in _common.proton_user(appid) if p.is_dir()]
            dirs += [p for p in _common.steam_userdata(appid) if p.is_dir()]
            inst = _installdir(appid)
            if inst:
                dirs += _common.game_dirs(inst)
        except (ValueError, OSError):
            continue
    for root in _common.steam_roots():
        for rel_vdf in ("steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"):
            vdf = root / rel_vdf
            if vdf.is_file():
                files.append(vdf)
    return _safe_mount_targets(dirs), _safe_mount_targets(files)


def sandbox_argv(argv: List[str], dirs: List[Path], files: List[Path], env: Dict[str, str]) -> List[str]:
    _probe()
    cmd = [_state["bwrap"], "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--ro-bind-try", "/etc/localtime", "/etc/localtime",   # local time for save timestamps
           "--ro-bind", str(PY_MODULES), str(PY_MODULES)]
    for target in _safe_mount_targets([*dirs, *files]):
        cmd += ["--ro-bind-try", str(target), str(target)]
    for key, value in env.items():
        cmd += ["--setenv", key, value]
    return cmd + ["--"] + argv


def sandbox_exec(argv: List[str], dirs: List[Path], files: List[Path], env: Dict[str, str], timeout: float = TIMEOUT) -> subprocess.CompletedProcess:
    """Drain both binary pipes concurrently, retaining at most their byte budgets.

    A reader cannot spend the host's memory by logging. Overflow and timeout
    kill and reap the child before returning; neither triggers in-process fallback.
    """
    command = sandbox_argv(argv, dirs, files, env)
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                            stdin=subprocess.DEVNULL, env=_clean_child_env())
    deadline = time.monotonic() + timeout
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    failures = []
    lock = threading.Lock()
    done = threading.Event()
    finished = 0

    def kill():
        try:
            proc.kill()
        except OSError:  # It may already have exited.
            pass

    def drain(name, pipe, budget):
        nonlocal finished
        try:
            with pipe:
                while True:
                    chunk = pipe.read(min(_PIPE_CHUNK, budget - len(buffers[name]) + 1))
                    if not chunk:
                        break
                    room = budget - len(buffers[name])
                    buffers[name].extend(chunk[:room])
                    if len(chunk) > room:
                        with lock:
                            failures.append(name)
                        kill()
                        done.set()
                        break
        except OSError:
            with lock:
                failures.append(name + " read")
            kill()
            done.set()
        finally:
            with lock:
                finished += 1
                if finished == 2:
                    done.set()

    threads = [threading.Thread(target=drain, args=(name, pipe, budget), daemon=True)
               for name, pipe, budget in (("stdout", proc.stdout, MAX_OUTPUT), ("stderr", proc.stderr, MAX_STDERR))]
    try:
        for thread in threads:
            thread.start()
        if not done.wait(max(0, deadline - time.monotonic())):
            raise subprocess.TimeoutExpired(command, timeout)
        proc.wait(timeout=max(0, deadline - time.monotonic()))
        if failures:
            raise ReaderOutputLimit(f"reader {failures[0]} exceeds the sandbox limit or pipe failed")
    finally:
        if proc.poll() is None:
            kill()
        proc.wait()
        # bubblewrap tears down its namespace with the child. A stray inherited
        # descriptor must not hold up the caller on hosts without that guarantee.
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=0.2)
    return subprocess.CompletedProcess(command, proc.returncode, bytes(buffers["stdout"]), bytes(buffers["stderr"]))


def _clean(value: Any, depth: int = 0) -> Any:
    if depth > MAX_DEPTH:
        return None
    if isinstance(value, str):
        return value[:MAX_STRING]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value if value == value and abs(value) < 1e18 else None
    if isinstance(value, list):
        return [_clean(v, depth + 1) for v in value[:512]]
    if isinstance(value, dict):
        return {str(k)[:128]: _clean(v, depth + 1) for k, v in list(value.items())[:256]}
    return str(value)[:MAX_STRING]


def _text_fields(row, keys):
    return {key: row[key][:MAX_STRING] for key in keys if isinstance(row.get(key), str)}


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e18


def _icon_path(value, prefix):
    if not isinstance(value, str) or len(value) > MAX_STRING or not value.startswith(prefix):
        return False
    parts = value[len(prefix):].split("/")
    return all(part not in ("", ".", "..") and re.fullmatch(r"[\w. -]+", part) for part in parts)


def _clean_icon(icon):
    if not isinstance(icon, str):
        return None
    if not icon.startswith("img:"):
        icon = icon[:MAX_STRING]
        # The plain icon name indexes a JavaScript object in the renderer.
        return icon if ICON_NAME.fullmatch(icon) and icon != "constructor" else None
    path, sep, version = icon.partition("?v=")
    if len(icon) <= MAX_STRING and _icon_path(path, "img:icons/") and (
            not sep or re.fullmatch(r"[0-9]{1,20}", version)):
        return icon
    return None


def _clean_person(row):
    person = _text_fields(row, ("key", "name", "ach_key", "value", "cls"))
    icon = _clean_icon(row.get("icon"))
    if icon is not None:
        person["icon"] = icon
    icon_rel = row.get("icon_rel")
    if _icon_path(icon_rel, "ddsaves/data/") and Path(icon_rel).suffix.lower() in (
            ".png", ".jpg", ".jpeg", ".webp", ".svg"):
        person["icon_rel"] = icon_rel
    if isinstance(row.get("alive"), bool):
        person["alive"] = row["alive"]
    for key in ("done", "total"):
        value = row.get(key)
        if type(value) is int and abs(value) < 2 ** 53:
            person[key] = value
    return person


def _clean_rows(row, key, limit, clean_row, result):
    rows = row.get(key)
    if isinstance(rows, list):
        result[key] = [cleaned for entry in rows[:limit]
                       if isinstance(entry, dict) and (cleaned := clean_row(entry))]


def _clean_group(row):
    group = _text_fields(row, ("kind", "label"))
    if isinstance(row.get("wide"), bool):
        group["wide"] = row["wide"]
    _clean_rows(row, "people", MAX_PEOPLE, _clean_person, group)
    return group


def _clean_fact(row):
    fact = _text_fields(row, ("id", "label", "value", "cls"))
    icon = _clean_icon(row.get("icon"))
    if icon is not None:
        fact["icon"] = icon
    picture = row.get("picture")
    if isinstance(picture, str) and len(picture) <= 64 and ICON_NAME.fullmatch(picture):
        fact["picture"] = picture
    if _number(row.get("value")):
        fact["value"] = str(row["value"])
    if row.get("extra") is True:
        fact["extra"] = True
    _clean_rows(row, "people", MAX_PEOPLE, _clean_person, fact)
    _clean_rows(row, "groups", MAX_GROUPS, _clean_group, fact)
    if fact.get("groups") == []:
        del fact["groups"]  # The renderer takes the group branch even for an empty array.
    return fact


def validate_card(raw: Any) -> Optional[Dict[str, Any]]:
    """Shape-check a card that came from the child; unknown keys are dropped, texts are capped."""
    if not isinstance(raw, dict):
        return None
    card: Dict[str, Any] = {}
    for key in ("place", "chapter", "objective", "source_path", "save_picture", "reason"):
        v = raw.get(key)
        card[key] = v[:MAX_STRING] if isinstance(v, str) else None
    for key in ("observed_at", "play_seconds"):
        v = raw.get(key)
        card[key] = float(v) if _number(v) else None
    progress = raw.get("progress")
    card["progress"] = _clean(progress) if isinstance(progress, dict) else {}
    card["facts"] = []
    _clean_rows(raw, "facts", MAX_FACTS, _clean_fact, card)
    for key in ("proven", "unproven"):
        values = raw.get(key)
        card[key] = [x[:128] for x in values[:256] if isinstance(x, str)] if isinstance(values, list) else []
    for key in ("fact_sources", "nonmonotonic"):
        v = raw.get(key)
        if isinstance(v, dict):
            card[key] = {str(k)[:128]: str(x)[:128] for k, x in list(v.items())[:128]}
    return card


def _in_process(slug: str) -> Optional[Dict[str, Any]]:
    mod = importlib.import_module(f"ddsaves.{slug}")
    return mod.read(None)


def read_card(slug: str, appid: Optional[int] = None, lang: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Card dict from the reader `ddsaves.<slug>`, sandboxed when possible. None when the reader is absent."""
    card = _read_card(slug, appid, lang)
    source = card.get("source_path") if isinstance(card, dict) else None
    if source and not _common.own_saves([Path(source)]):
        # Readers skip these folders themselves; whatever slips through still must not reach another player's page.
        return _common.empty("the save belongs to another Steam account of this device")
    return card


def _read_card(slug: str, appid: Optional[int], lang: Optional[str]) -> Optional[Dict[str, Any]]:
    if _module_file(slug) is None:
        return None
    sandbox = status()
    if not sandbox["sandboxed"]:
        return _in_process(slug)
    appids = reader_appids(slug)
    if isinstance(appid, int) and not isinstance(appid, bool) and 0 < appid < 2 ** 32:
        appids = sorted(set(appids) | {appid})
    dirs, files = bind_targets(appids, slug)
    home = str(_common.deck_home())
    env = {"HOME": home, "CONTINUE_HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "CONTINUE_LANG": lang or os.environ.get("CONTINUE_LANG", "en")}
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        env[name] = str(_common.xdg_base(name))
    libraries = _common.steam_libraries()
    if libraries:
        env[_common.LIBRARIES_ENV] = json.dumps([str(p) for p in libraries])
    places = _common.current_places()
    if places:
        env[_common.OWN_PLACES_ENV] = json.dumps(places)
    env[_common.OTHER_ACCOUNTS_ENV] = ",".join(sorted(_common.other_accounts()))
    try:
        proc = sandbox_exec([sandbox["python"], "-I", "-B", str(RUNNER), slug], dirs, files, env)
    except subprocess.TimeoutExpired:
        return {"error": f"reader timeout after {TIMEOUT:g}s (sandbox)"}
    except ReaderOutputLimit as error:
        return {"error": str(error)}
    except OSError as error:
        return {"error": f"sandbox execution failed: {type(error).__name__}"}
    out = proc.stdout[:MAX_OUTPUT + 1]
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        return {"error": f"sandbox exit {proc.returncode}: {err[-300:]}"}
    if len(out) > MAX_OUTPUT:
        return {"error": "reader output exceeds the sandbox limit"}
    try:
        raw = json.loads(out.decode("utf-8", "strict") or "null")
    except UnicodeDecodeError:
        return {"error": "reader returned invalid UTF-8 protocol output"}
    except ValueError:
        return {"error": "reader returned no JSON card"}
    if isinstance(raw, dict) and isinstance(raw.get("error"), str) and len(raw) == 1:
        return {"error": raw["error"][:300]}
    card = validate_card(raw)
    return card if card is not None else {"error": "reader returned no card"}
