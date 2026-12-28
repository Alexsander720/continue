"""Where the player stopped, read from the saves on this device. Offline and read-only.

A reader (ddsaves/<slug>.py) returns {place, chapter, objective, progress, facts, ...}; hubcard.block_from_save makes
the first lines of the card from it. A field is a fact only when it was read from the file, never when it was guessed.
"""
import hashlib
import logging
import os
import re
import threading

from ddsaves import _common
from ui_i18n import date_text, t

_CURRENT = threading.local()   # only bind folders for the card this executor thread is reading
_LAST_REASONS = {}
_LAST_REASONS_LOCK = threading.Lock()
_LOG = logging.getLogger("continue.deck_saves")


def safe_diagnostic(value):
    """Only stable codes cross the reader boundary; exception messages are untrusted."""
    if isinstance(value, str) and value in {
            "PermissionError", "FileNotFoundError", "OSError", "ValueError", "TypeError",
            "RuntimeError", "TimeoutError", "OverflowError", "reader_error"}:
        return value
    for kind in (PermissionError, FileNotFoundError, OSError, ValueError, TypeError,
                 RuntimeError, TimeoutError, OverflowError):
        if type(value) is kind:
            return kind.__name__
    return "reader_error"


def _record_empty_reason(slug, appid, reason):
    """Log a safe empty-save code once; never retain or log a reader's raw reason."""
    text = "reader_empty" if reason else ""
    with _LAST_REASONS_LOCK:
        known = _LAST_REASONS.pop(slug, "")
        if text:
            _LAST_REASONS[slug] = text
    if text and text != known:
        _LOG.info("Continue?: %s (%s) empty save: %s", slug, appid, text)
        try:
            import decky  # type: ignore
            if getattr(decky, "logger", None) is not None and decky.logger is not _LOG:
                decky.logger.info("Continue?: %s (%s) empty save: %s", slug, appid, text)
        except Exception:
            pass


def _slot(r):
    """What tells one playthrough from another (session_delta): a digest of the save file's path and the clock inside it."""
    path = os.path.normcase(str(r.get("source_path") or ""))
    return {"slot": hashlib.sha256(path.encode("utf-8", "replace")).hexdigest()[:12] if path else "",
            "play_seconds": r.get("play_seconds")}


def _dd(slug, data_dir=None):
    import reader_sandbox
    import save_picture
    appid = getattr(_CURRENT, "appid", None)
    r = reader_sandbox.read_card(slug, appid)   # None: this build has no such reader
    if r is None:
        return None
    if r.get("error"):
        raise RuntimeError(safe_diagnostic(r["error"]))
    if not r.get("source_path"):
        _record_empty_reason(slug, appid, r.get("reason"))
        return None
    with _LAST_REASONS_LOCK:
        _LAST_REASONS.pop(slug, None)
    observed = r.get("observed_at")
    prog = dict(r.get("progress") or {})
    if r.get("objective"):
        prog.setdefault("objective_desc", r["objective"])
    return {"save": {"place": r.get("place"), "chapter": r.get("chapter"), "observed_at": observed, **_slot(r),
                     "progress": prog, "unproven": list(r.get("unproven") or [])},
            "facts": r.get("facts") or [], "sub": "",
            "detail": t("saved_on", date=date_text(observed)) if observed else "",
            "shot": save_picture.publish(r.get("save_picture"), r.get("source_path"), appid, data_dir), "_r": r}


def _plain(slug):
    def reader(data_dir):
        out = _dd(slug, data_dir)
        if out:
            out.pop("_r", None)
        return out
    reader.slug = slug
    return reader


uncharted_lot = _plain("uncharted_lot")

READERS = {
    367520: _plain("hollow_knight"),
    1809540: _plain("nine_sols"),
    1092790: _plain("inscryption"),
    391540: _plain("undertale"),
    646570: _plain("slay_the_spire"),
    424840: _plain("little_nightmares"),
    2149010: _plain("little_nightmares_enhanced"),
    860510: _plain("little_nightmares_2"),
    2651280: _plain("spider_man_2"),
    2129530: _plain("reanimal"),
    108710: _plain("alan_wake"),
    524220: _plain("nier_automata"),
    532210: _plain("life_is_strange_2"),
    2420110: _plain("horizon_forbidden_west"),
    1903340: _plain("expedition_33"),
    2172010: _plain("until_dawn"),
    2124490: _plain("silent_hill_2"),
    1426210: _plain("it_takes_two"),
    990080: _plain("hogwarts_legacy"),   # compressed saves need `ooz`, which only a PC can have
    1874000: _plain("life_is_strange_double_exposure"),
    2322010: _plain("god_of_war_ragnarok"),
    2531310: _plain("the_last_of_us_part_ii"),
    1659420: uncharted_lot,
    541570: _plain("sally_face"),
    4358690: _plain("graveyard_keeper_2"),
    1145360: _plain("hades"),
    1145350: _plain("hades2"),
    2379780: _plain("balatro"),
    2215430: _plain("ghost_of_tsushima"),
    2592160: _plain("dispatch"),
    2947440: _plain("silent_hill_f"),
    731490: _plain("crash_bandicoot"),
    588650: _plain("dead_cells"),
    413150: _plain("stardew_valley"),
    504230: _plain("celeste"),
    1091500: _plain("cyberpunk2077"),
    1313140: _plain("cult_of_the_lamb"),
    1850570: _plain("death_stranding_dc"),
    362680: _plain("fran_bow"),
}
EDITION_OF = {2149010: 424840}   # another edition of a game shows the pictures of the first one

try:   # a build of one's own may add readers that are not published
    from deck_saves_private import READERS as _PRIVATE  # noqa: E402
    READERS.update(_PRIVATE)
except ImportError:
    pass

# A reader whose file is not in this build must not be listed: the card would promise "no saves found" instead of
# "this game is not supported yet", and a description from the community would not get its turn.
_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ddsaves")
for _appid in [a for a, fn in READERS.items()
               if hasattr(fn, "slug") and not os.path.isfile(os.path.join(_SHIPPED, fn.slug + ".py"))]:
    del READERS[_appid]


# Health, lives, the current chapter, the jokers in hand are written "3 / 5" too, but a full one there is not a finished collection.
_NOT_COLLECTED = frozenset({"hp", "hit_points", "health", "lives", "episode", "chapter", "chapter_num", "story_chapter",
                            "alive_count", "dispatches", "jokers", "magick"})
_COUNTER = re.compile(r"\s*(\d{1,9})\s*/\s*(\d{1,9})\s*")


def _counters(facts):
    """Every reader writes its counters alike, "27 / 36"; a finished one is marked `full`, and the card colours it.

    A bare zero ("Photos: 0") says nothing about where you are, so it waits until there is something to count.
    """
    out = []
    for f in facts or []:
        if isinstance(f, dict) and f.get("value") == "0":
            continue
        m = _COUNTER.fullmatch(f["value"]) if isinstance(f, dict) and isinstance(f.get("value"), str) else None
        if m:
            f = dict(f, value=f"{m[1]} / {m[2]}")
            if int(m[1]) >= int(m[2]) > 1 and f.get("id") not in _NOT_COLLECTED:
                f["full"] = True
        out.append(f)
    return out


def read(appid, data_dir, places=None):
    """`places`: where a copy that is not from Steam keeps its files (shortcut_places.find)."""
    with _common.own_places(places):
        r = _read(appid, data_dir)
    if r and r.get("facts"):
        r["facts"] = _counters(r["facts"])
    return r


def _read(appid, data_dir):
    original_appid = appid
    try:
        appid = int(appid)
    except (TypeError, ValueError, OverflowError) as e:
        return {"error": safe_diagnostic(e)}
    fn = READERS.get(appid)
    if not fn:
        import community_readers
        r = community_readers.read(original_appid, data_dir)
        if r is None:
            return None
        progress = dict(r.get("progress") or {})
        if r.get("objective"):
            progress["objective_desc"] = r["objective"]
        return {"save": {"place": r.get("place"), "chapter": r.get("chapter"), "observed_at": r.get("observed_at"), **_slot(r),
                         "progress": progress, "unproven": r.get("unproven", [])},
                "facts": r["facts"], "_r": r, "shot": None}
    previous = getattr(_CURRENT, "appid", None)
    _CURRENT.appid = appid
    try:
        result = fn(data_dir)
        if result and result.get("error"):
            result = dict(result, error=safe_diagnostic(result["error"]))
        return result
    except Exception as e:  # a broken save must not break the page of the game
        return {"error": safe_diagnostic(e)}
    finally:
        _CURRENT.appid = previous
