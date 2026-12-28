"""Bounded, local per-game card layouts. Never reads or modifies game saves."""
from __future__ import annotations
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import unicodedata

SECTION_KEYS = ("place", "objective", "achievements", "note", "screenshot")
# Every name the readers give to "how long this save has been played".
PLAYTIME_FACT_IDS = frozenset({
    "play_seconds", "play_minutes", "play_time", "play_time_seconds", "play_time_minutes", "playtime", "playtime_seconds",
    "playtime_minutes", "active_time", "active_gameplay_seconds", "save_time", "time_played", "hours_played", "hours",
})
CHARACTER_FACT_IDS = frozenset({"alive_count", "alive", "characters", "people", "party", "survivors", "companions"})
# How much of a save the card shows: three facts, the ones that matter (what a reader calls extra is off), or everything.
DETAILS = ("few", "main", "all")
FEW_FACTS = 3
MAX_HIDDEN_FACTS = 64
MAX_ORDER_FACTS = 64
MAX_CUSTOM_FACTS = 8
MAX_LABEL_LEN = 40
MAX_VALUE_LEN = 60
MAX_BYTES = 512 * 1024
_LOCK = threading.RLock()
_ID = re.compile(r"[a-z0-9_:\-]{1,64}\Z")
_CUSTOM = re.compile(r"custom_[a-z0-9_-]{1,32}\Z")


def validate_appid(appid):
    if type(appid) is int and 1 <= appid <= 0xffffffff:
        return str(appid)
    if isinstance(appid, str) and re.fullmatch(r"[1-9][0-9]{0,9}", appid) and int(appid) <= 0xffffffff:
        return appid
    raise ValueError("Invalid AppID")


def default_layout():
    # `details` is one of DETAILS, or None: what is chosen for all games. The two lists are the fields the player switched
    # off and on by hand; they win over it.
    return {"details": None, "hidden_facts": [], "shown_facts": [], "fact_order": [],
            "sections": {k: True for k in SECTION_KEYS}, "custom_facts": []}


def _text(value, limit):
    return "".join(c for c in value if not unicodedata.category(c).startswith("C"))[:limit].strip() if isinstance(value, str) else ""


def sanitize_layout(raw):
    result = default_layout()
    if not isinstance(raw, dict):
        return result
    if raw.get("details") in DETAILS:
        result["details"] = raw["details"]
    for key, cap in (("hidden_facts", MAX_HIDDEN_FACTS), ("shown_facts", MAX_HIDDEN_FACTS), ("fact_order", MAX_ORDER_FACTS)):
        items = raw.get(key)
        if isinstance(items, list):
            result[key] = list(dict.fromkeys(x for x in items if isinstance(x, str) and _ID.fullmatch(x)))[:cap]
    sections = raw.get("sections")
    if isinstance(sections, dict):
        result["sections"].update({k: sections[k] for k in SECTION_KEYS if type(sections.get(k)) is bool})
    custom = raw.get("custom_facts")
    if isinstance(custom, list):
        used = set()
        for item in custom[:MAX_CUSTOM_FACTS]:
            if not isinstance(item, dict):
                continue
            label, value = _text(item.get("label"), MAX_LABEL_LEN), _text(item.get("value"), MAX_VALUE_LEN)
            if not label:
                continue
            ident = item.get("id")
            if not isinstance(ident, str) or not _CUSTOM.fullmatch(ident) or ident in used:
                ident = next("custom_" + str(n) for n in range(1, 9) if "custom_" + str(n) not in used)
            used.add(ident)
            result["custom_facts"].append({"id": ident, "label": label, "value": value})
    return result


_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    ) if tag
)


def _stat_is_link(info) -> bool:
    if stat.S_ISLNK(getattr(info, "st_mode", 0)):
        return True
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _path(data_dir):
    root = Path(os.path.abspath(os.fspath(data_dir)))
    path = root / "card_layout.json"
    for candidate in (path, *path.parents):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if _stat_is_link(info):
            raise ValueError("Unsafe layout path")
    if path.exists() and not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Layout must be a regular file")
    return path


def _load(path):
    data = None
    last_err = None
    for attempt in range(5):
        try:
            with path.open("rb") as stream:
                data = stream.read(MAX_BYTES + 1)
            last_err = None
            break
        except FileNotFoundError:
            return {}
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.01 * (attempt + 1))
    if last_err is not None:
        raise last_err
    if len(data) > MAX_BYTES:
        raise ValueError("Layout file too large")
    try:
        raw = json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("Invalid layout file") from None
    if not isinstance(raw, dict):
        raise ValueError("Invalid layout file")
    return raw


def get_game_layout(data_dir, appid):
    key = validate_appid(appid)
    with _LOCK:
        return sanitize_layout(_load(_path(data_dir)).get(key))


def _store(data_dir, appid, layout):
    key = validate_appid(appid)
    with _LOCK:
        path = _path(data_dir)
        raw = _load(path)
        if layout is None:
            raw.pop(key, None)
        else:
            raw[key] = sanitize_layout(layout)
        encoded = json.dumps(raw, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_BYTES:
            raise ValueError("Layout file too large")
        path.parent.mkdir(parents=True, exist_ok=True)
        _path(data_dir)
        fd, temporary = tempfile.mkstemp(prefix=".card_layout-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            _path(data_dir)
            last_err = None
            for attempt in range(8):
                try:
                    os.replace(temporary, path)
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.015 * (attempt + 1))
            if last_err is not None:
                raise last_err
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return sanitize_layout(raw.get(key))


def set_game_layout(data_dir, appid, layout):
    if not isinstance(layout, dict):
        raise ValueError("Layout must be an object")
    if len(json.dumps(layout, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise ValueError("Layout payload too large")
    return _store(data_dir, appid, layout)


def reset_game_layout(data_dir, appid):
    """Order, switches and hidden fields go back to normal. Fields the player wrote stay: each has its own Remove button."""
    own = get_game_layout(data_dir, appid)["custom_facts"]
    return _store(data_dir, appid, {"custom_facts": own} if own else None)


def fact_label(fact):
    """What the settings call a field. A panel of several counters has no label of its own: its headings name it."""
    label = fact.get("label")
    if isinstance(label, str) and label.strip():
        return label
    names = []
    for group in fact.get("groups") or []:
        name = group.get("label") if isinstance(group, dict) else None
        name = re.sub(r"\s*[\u00b7:]\s*\d+(\s*/\s*\d+)?\s*$", "", name).strip() if isinstance(name, str) else ""   # "In your pocket \u00b7 2"
        if name and name not in names:
            names.append(name)
    return ", ".join(names)


def _inside(fact, limit=160):
    """What a panel of several things holds, in one line for the settings: its heading alone does not say what you switch on."""
    parts = []
    for group in fact.get("groups") or []:
        cells = group.get("people") if isinstance(group, dict) else None
        cells = [cell for cell in cells if isinstance(cell, dict)] if isinstance(cells, list) else []
        if not cells:
            continue
        if group.get("kind") == "ach":   # which of them are unlocked, Steam says later, in the page itself
            parts.append(str(len(cells)))
        elif group.get("kind") == "fav" and not all(cell.get("value") or cell.get("done") for cell in cells):
            parts.append(f"{sum(bool(cell.get('done')) for cell in cells)} / {len(cells)}")   # pictures, some still missing
        else:
            parts += [" ".join(str(cell[key]) for key in ("name", "value") if cell.get(key)) for cell in cells]
    line = ""
    for part in filter(None, parts):
        if line and len(line) + len(part) + 3 > limit:
            return line + " \u2026"
        line += (" \u00b7 " if line else "") + part
    return line[:limit]


def _by_default(facts, details):
    """The ids that are on before the player touches anything.

    Readers call a field `extra` when the card says enough without it. Steam shows the play time of its own accord, so the
    time from the save is extra everywhere. When little else is left, the first extra ones step in: a card between two runs
    of Balatro has nothing but them."""
    if details == "all":
        return {fact["id"] for fact in facts}
    extra = [fact["id"] for fact in facts if fact.get("extra") is True and fact["id"] not in PLAYTIME_FACT_IDS]
    main = [fact["id"] for fact in facts if fact.get("extra") is not True and fact["id"] not in PLAYTIME_FACT_IDS]
    main += extra[:max(0, 2 - len(main))]
    return set(main[:FEW_FACTS] if details == "few" else main) or {fact["id"] for fact in facts}


def apply_card_layout(card, appid, data_dir, settings=None):
    result = copy.deepcopy(card) if isinstance(card, dict) else {}
    try:
        layout = get_game_layout(data_dir, appid)
    except (ValueError, OSError):
        layout = default_layout()
    settings = settings if isinstance(settings, dict) else {}
    hidden, shown = set(layout["hidden_facts"]), set(layout["shown_facts"])
    named, facts, available, seen = [], [], [], set()
    source = result.get("facts")
    source = source if isinstance(source, list) else []
    for custom, items in ((False, source), (True, layout["custom_facts"])):
        for original in items:
            if not isinstance(original, dict):
                continue
            fact = dict(original)
            if not custom:
                raw_id = fact.get("id")
                achievement = ((isinstance(raw_id, str) and raw_id in {"achievements", "episode_left", "chapter_achievements"})
                               or fact.get("section") == "achievements")
                if achievement and (fact.get("hidden") or fact.get("secret")) and fact.get("unlocked") is not True:
                    continue
                groups = fact.get("groups")
                if isinstance(groups, list):
                    cleaned = []
                    for group in groups:
                        if not isinstance(group, dict):
                            continue
                        if group.get("kind") == "ach":
                            if not layout["sections"]["achievements"]:
                                continue
                            group = dict(group)
                            people = group.get("people")
                            people = people if isinstance(people, list) else []
                            group["people"] = [
                                person for person in people if isinstance(person, dict) and not (
                                    (person.get("hidden") or person.get("secret")) and person.get("unlocked") is not True)]
                        cleaned.append(group)
                    fact["groups"] = cleaned
                    if not cleaned and any(isinstance(g, dict) and g.get("kind") == "ach" for g in groups):
                        continue
                if achievement and not layout["sections"]["achievements"]:
                    continue
            ident = fact.get("id")
            if not isinstance(ident, str) or not _ID.fullmatch(ident):
                seed = str(fact.get("key") or fact.get("icon") or fact.get("label") or "fact").split("?", 1)[0]
                ident = re.sub(r"[^a-z0-9_:\-]", "_", seed.lower())[:48].strip("_")
                if fact.get("icon") == "clock" and not fact.get("key"):
                    ident = "playtime"
                ident = ident or "fact_" + hashlib.sha256(seed.encode()).hexdigest()[:16]
            if not custom and ident.startswith("custom_"):
                ident = "reader_" + ident[:57]
            base, n = ident, 2
            while ident in seen:
                ident = base[:58] + "_" + str(n)
                n += 1
            seen.add(ident)
            fact["id"] = ident
            if custom:
                fact["custom"] = True
                fact["icon"] = "tag"
            named.append(fact)
    details = layout["details"] or settings.get("card_details") or "main"
    usual = _by_default([fact for fact in named if not fact.get("custom")], details)
    for fact in named:
        ident = fact["id"]
        extra = not fact.get("custom") and ident not in usual
        fact.pop("extra", None)
        off = ident in hidden or (extra and ident not in shown)
        label, value = fact_label(fact), str(fact.get("value") if fact.get("value") is not None else "")
        if not label:   # a bare value names itself; the internal id is never shown while there is anything else
            label, value = (value, "") if value else (ident, "")
        people = ident in CHARACTER_FACT_IDS or fact.get("has_characters") is True or bool(fact.get("characters") or fact.get("people"))
        available.append({"id": ident, "label": label, "value": value, "hidden": off, "custom": bool(fact.get("custom")), "people": people})
        inside = "" if value else _inside(fact)
        if inside:
            available[-1]["inside"] = inside
        if not off:
            facts.append(fact)
    rank = {ident: i for i, ident in enumerate(layout["fact_order"])}
    facts.sort(key=lambda f: rank.get(f["id"], len(rank)))
    result["facts"] = facts
    available.sort(key=lambda f: rank.get(f["id"], len(rank)))
    result["available_facts"], result["card_details"] = available, details
    sections = layout["sections"]
    result["layout_sections"] = dict(sections)
    def clear(obj, keys):
        if isinstance(obj, dict):
            for key in keys:
                if key in obj:
                    obj[key] = None
    if not sections["place"]:
        clear(result, ("place", "chapter"))
        clear(result.get("save"), ("place", "chapter"))
        clear(result.get("block"), ("title", "sub", "kicker", "place"))
    if not sections["objective"]:
        clear(result, ("objective",))
        save = result.get("save")
        clear(save.get("progress") if isinstance(save, dict) else None, ("objective_desc",))
        clear(result.get("block"), ("objective", "objective_detail", "detail"))
    if not sections["note"]:
        clear(result, ("note", "controls"))
        clear(result.get("universal"), ("auto_controls",))
    if not sections["screenshot"]:
        clear(result, ("screenshot", "latest_screenshot"))
        clear(result.get("media"), ("shot",))
        clear(result.get("universal"), ("screenshot_data_url", "has_screenshot", "screenshot_mtime", "screenshot_source"))
    if not sections["achievements"]:
        clear(
            result.get("universal"),
            (
                "achievements_unlocked",
                "achievements_total",
                "last_achievement_name",
                "last_achievement_ts",
                "last_achievement_text",
                "next_achievement_name",
                "next_achievement_progress",
            ),
        )
    return result
