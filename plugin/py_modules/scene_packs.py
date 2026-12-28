"""Optional scene packs: local looping backgrounds a player installs per game.

A pack is a folder ``<data>/scenes/<appid>/<pack>/`` with ``scene.json`` and its videos. Continue? ships no packs and
never downloads one: they are imported from a ZIP in Downloads or copied by hand. Packs are data only, so nothing
except the JSON manifest and MP4/WebM video is accepted, and every path stays inside the pack folder.
"""
import json
import os
import re
import shutil
import stat
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path

SCHEMA = 1
MANIFEST = "scene.json"
MAX_MANIFEST = 64 * 1024
MAX_SCENES = 12
MAX_PACKS = 8
MAX_FILE = 2 * 1024 ** 3
MAX_TOTAL = 6 * 1024 ** 3
MAX_ARCHIVE = MAX_TOTAL + 16 * 1024 ** 2
MAX_ENTRIES = 512
FREE_RESERVE = 1024 ** 3
RELEASE_SECONDS = 8
_change = threading.Lock()   # one import or removal at a time
VIDEO = (".mp4", ".webm")
CUTS = ("wide", "tv")
LANGS = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
ZIP_NAME = re.compile(r"continue-scene-[A-Za-z0-9._-]{1,80}\.zip", re.I)
_ID = r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?"
_MODE = re.compile(rf"scene:{_ID}(?:/{_ID})?")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")


def valid_mode(mode):
    """Background choice stored per game: ``scene:<pack>`` follows the clock, ``scene:<pack>/<scene>`` is pinned."""
    return isinstance(mode, str) and _MODE.fullmatch(mode) is not None


def _names(value):
    if isinstance(value, str):
        value = {"en": value}
    if not isinstance(value, dict):
        raise ValueError("name")
    names = {k: v.strip() for k, v in value.items() if k in LANGS and isinstance(v, str) and 0 < len(v.strip()) <= 60
             and not re.search(r"[\x00-\x1f<>]", v)}
    if "en" not in names:
        raise ValueError("name")
    return names


def _file(value):
    if not isinstance(value, str) or not _FILE.fullmatch(value) or ".." in value or not value.lower().endswith(VIDEO):
        raise ValueError("file")
    return value


def validate(spec):
    """Return a normalized manifest or raise ValueError naming the part that is wrong."""
    if not isinstance(spec, dict) or spec.get("schema") != SCHEMA:
        raise ValueError("schema")
    appid = spec.get("appid")
    if type(appid) is not int or not 1 <= appid <= 0xFFFFFFFF:
        raise ValueError("appid")
    if not isinstance(spec.get("id"), str) or not re.fullmatch(_ID, spec["id"]):
        raise ValueError("id")
    rows = spec.get("scenes")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_SCENES:
        raise ValueError("scenes")
    scenes, seen, starts = [], set(), set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not re.fullmatch(_ID, row["id"]) or row["id"] in seen:
            raise ValueError("scene id")
        seen.add(row["id"])
        files = row.get("files")
        if not isinstance(files, dict) or not files or set(files) - set(CUTS):
            raise ValueError("files")
        scene = {"id": row["id"], "name": _names(row.get("name")), "files": {k: _file(v) for k, v in files.items()}}
        focus = row.get("focus_y", 40)
        if type(focus) not in (int, float) or not 0 <= focus <= 100:
            raise ValueError("focus_y")
        scene["focus_y"] = focus
        if row.get("from") is not None:
            clock = _TIME.fullmatch(row["from"]) if isinstance(row["from"], str) else None
            if not clock:
                raise ValueError("from")
            scene["from"] = int(clock[1]) * 60 + int(clock[2])
            if scene["from"] in starts:
                raise ValueError("from")
            starts.add(scene["from"])
        scenes.append(scene)
    if starts and (len(starts) != len(scenes) or len(scenes) < 2):
        raise ValueError("from")   # a schedule covers the whole day or is absent
    return {"schema": SCHEMA, "appid": appid, "id": spec["id"], "name": _names(spec.get("name")), "scenes": scenes}


def _plain(path):
    """Ordinary file or folder: no symlink, junction or other name-surrogate reparse point."""
    info = os.lstat(path)
    tag = getattr(info, "st_reparse_tag", 0)
    return not stat.S_ISLNK(info.st_mode) and not tag & 0x20000000


def _load(folder, appid):
    manifest = folder / MANIFEST
    if not _plain(folder) or not _plain(manifest) or manifest.stat().st_size > MAX_MANIFEST:
        raise ValueError("manifest")
    pack = validate(json.loads(manifest.read_text(encoding="utf-8-sig")))
    if pack["appid"] != appid or pack["id"] != folder.name:
        raise ValueError("folder")
    return pack


def _label(names, lang):
    return names.get(lang) or names["en"]


def media(data_dir, appid, lang="en"):
    """Usable packs of one game for its card. A scene whose files are gone disappears; the rest keeps working."""
    root = Path(data_dir) / "scenes" / str(int(appid))
    result = []
    try:
        with _change:
            _sweep(root)
        folders = sorted(p for p in root.iterdir() if re.fullmatch(_ID, p.name))
    except (OSError, ValueError):
        return result
    for folder in folders[:MAX_PACKS]:
        try:
            pack = _load(folder, int(appid))
        except (OSError, ValueError):
            continue
        scenes = []
        for scene in pack["scenes"]:
            files = {}
            for cut, name in scene["files"].items():
                try:
                    if _plain(folder / name) and (folder / name).stat().st_size:
                        files[cut] = f"scenes/{root.name}/{folder.name}/{name}?v={int((folder / name).stat().st_mtime)}"
                except OSError:
                    pass
            if files:
                scenes.append({"mode": f"scene:{pack['id']}/{scene['id']}", "name": _label(scene["name"], lang),
                               "files": files, "focus_y": scene["focus_y"], "from": scene.get("from")})
        if scenes:
            timed = len(scenes) > 1 and all(s["from"] is not None for s in scenes)
            result.append({"mode": f"scene:{pack['id']}" if timed else None, "name": _label(pack["name"], lang), "scenes": scenes})
    return result


def _is_video(head, name):
    return head[4:8] == b"ftyp" if name.lower().endswith(".mp4") else head.startswith(b"\x1a\x45\xdf\xa3")


def _sweep(root):
    """Roll back interrupted publications before removing disposable staging folders.

    Unknown/legacy backups have no reliable owner and must never be deleted.
    A named backup is removed only by a confirmed publication, or restored here.
    """
    if not (_plain(root.parent) and _plain(root) and root.is_dir()):
        raise ValueError("folder")
    for previous in root.glob(".previous-pack-*"):
        name = previous.name[len(".previous-pack-"):]
        if not re.fullmatch(_ID, name) or not _plain(previous) or not previous.is_dir():
            continue
        target = root / name
        displaced = root / f".import-{uuid.uuid4().hex}"
        moved = False
        if os.path.lexists(target):
            if not _plain(target) or not target.is_dir():
                raise ValueError("folder")
            os.replace(target, displaced)
            moved = True
        try:
            os.replace(previous, target)
        except OSError:
            if moved:
                os.replace(displaced, target)
            raise
    for leftover in root.glob(".import-*"):
        if _plain(leftover) and leftover.is_dir():
            shutil.rmtree(leftover, ignore_errors=True)


@contextmanager
def _archive_stream(archive):
    """Check size on the opened handle; bound every ZIP read even if it grows."""
    owned = not hasattr(archive, "read")
    stream = open(archive, "rb") if owned else archive
    try:
        position = stream.tell()
        size = stream.seek(0, os.SEEK_END)
        stream.seek(position)
        if size > MAX_ARCHIVE:
            raise ValueError("archive_size")

        class Bounded:
            def seek(self, offset, whence=0):
                result = stream.seek(offset, whence)
                if result > MAX_ARCHIVE:
                    raise ValueError("archive_size")
                return result

            def tell(self):
                return stream.tell()

            def seekable(self):
                return True

            def read(self, count=-1):
                remaining = MAX_ARCHIVE - stream.tell()
                data = stream.read(min(count, remaining + 1) if count >= 0 else remaining + 1)
                if len(data) > remaining:
                    raise ValueError("archive_size")
                return data

        yield Bounded()
    finally:
        if owned:
            stream.close()


def _move_aside(folder, target):
    """Rename an installed pack. Windows refuses while a video is open, and the player lets go a few seconds late."""
    deadline = time.monotonic() + RELEASE_SECONDS
    while True:
        try:
            return os.replace(folder, target)
        except OSError:
            if time.monotonic() >= deadline:
                raise ValueError("busy") from None
            time.sleep(0.25)


def import_zip(data_dir, archive, appid=None):
    """Install one pack. The previous copy of the same pack is replaced only after the new one is complete."""
    with _change:
        return _import_zip(data_dir, archive, appid)


def _import_zip(data_dir, archive, appid):
    data_dir = Path(data_dir)
    with _archive_stream(archive) as stream, zipfile.ZipFile(stream) as z:
        all_infos = z.infolist()
        if len(all_infos) > MAX_ENTRIES:
            raise ValueError("archive_entries")
        infos = [i for i in all_infos if not i.is_dir()]
        manifests = [i for i in infos if i.filename.rsplit("/", 1)[-1] == MANIFEST]
        if len(manifests) != 1 or manifests[0].file_size > MAX_MANIFEST:
            raise ValueError("manifest")
        base = manifests[0].filename[:-len(MANIFEST)]
        if not re.fullmatch(r"(?:[A-Za-z0-9 ._()-]{1,80}/)?", base) or base.startswith("."):
            raise ValueError("manifest")
        pack = validate(json.loads(z.read(manifests[0]).decode("utf-8-sig")))
        if appid is not None and pack["appid"] != int(appid):
            raise ValueError("other_game")
        wanted = {name for scene in pack["scenes"] for name in scene["files"].values()}
        entries = {}
        for info in infos:
            if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                raise ValueError("file")
            name = info.filename[len(base):] if info.filename.startswith(base) else None
            if name in wanted:
                if name in entries or not 0 < info.file_size <= MAX_FILE:
                    raise ValueError("file")
                entries[name] = info
        if set(entries) != wanted:
            raise ValueError("missing_file")
        total = sum(i.file_size for i in entries.values())
        root = data_dir / "scenes" / str(pack["appid"])
        for folder in (data_dir / "scenes", root):
            folder.mkdir(parents=True, exist_ok=True)
            if not _plain(folder):
                raise ValueError("folder")
        _sweep(root)
        if total > MAX_TOTAL or shutil.disk_usage(root).free < total + FREE_RESERVE:
            raise ValueError("no_space")
        target, stage = root / pack["id"], root / f".import-{uuid.uuid4().hex}"
        if not os.path.lexists(target) and sum(1 for p in root.iterdir() if re.fullmatch(_ID, p.name)) >= MAX_PACKS:
            raise ValueError("limit")
        previous = root / f".previous-pack-{pack['id']}"
        stage.mkdir()
        try:
            for name, info in entries.items():
                with z.open(info) as source, open(stage / name, "xb") as out:
                    head = source.read(16)
                    if not _is_video(head, name):
                        raise ValueError("file")
                    out.write(head)
                    shutil.copyfileobj(source, out, 1 << 20)
            (stage / MANIFEST).write_bytes(z.read(manifests[0]))
            if os.path.lexists(target):
                if not _plain(target):
                    raise ValueError("folder")
                _move_aside(target, previous)
            try:
                os.replace(stage, target)
            except OSError:
                if previous.exists():
                    os.replace(previous, target)
                raise
            # Publication returned successfully: the previous copy is now disposable.
            if previous.exists():
                os.replace(previous, root / f".import-{uuid.uuid4().hex}")
        finally:
            _sweep(root)
    timed = pack["scenes"][0].get("from") is not None
    return {"ok": True, "appid": pack["appid"], "pack": pack["id"], "scenes": len(pack["scenes"]), "bytes": total,
            "mode": "scene:" + pack["id"] + ("" if timed else "/" + pack["scenes"][0]["id"])}


def remove(data_dir, appid, pack):
    """Delete the installed copy of one pack. The ZIP it came from is not touched."""
    if not isinstance(pack, str) or not re.fullmatch(_ID, pack):
        return {"ok": False, "error": "not_found"}
    root = Path(data_dir) / "scenes" / str(int(appid))
    folder = root / pack
    with _change:
        try:
            if not (_plain(root.parent) and _plain(root) and _plain(folder) and folder.is_dir()):
                return {"ok": False, "error": "not_found"}
        except OSError:
            return {"ok": False, "error": "not_found"}
        try:
            _move_aside(folder, root / f".import-{uuid.uuid4().hex}")   # a failure leaves the pack whole
        except ValueError:
            return {"ok": False, "error": "busy"}
        _sweep(root)
    return {"ok": True}


def import_from_downloads(data_dir, appid, search_dirs=None):
    """Import the newest ``continue-scene-*.zip`` for this game from the usual exchange folders."""
    if search_dirs is None:
        import profile_sync
        search_dirs = [path for _name, path in profile_sync.default_exchange_dirs()]
    found = []
    for folder in search_dirs:
        try:
            for path in Path(folder).iterdir():
                if ZIP_NAME.fullmatch(path.name) and _plain(path) and path.is_file():
                    found.append((path.stat().st_mtime, path))
        except OSError:
            continue
    error = "not_found"
    for _mtime, path in sorted(found, key=lambda item: -item[0])[:16]:
        try:
            return import_zip(data_dir, path, appid)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as problem:
            reason = str(problem) if type(problem) is ValueError else "damaged"
            if reason != "other_game" and error == "not_found":
                error = reason if re.fullmatch(r"[a-z_ ]{1,20}", reason) else "damaged"
    return {"ok": False, "error": error}
