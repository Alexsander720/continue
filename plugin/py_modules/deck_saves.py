"""«Где остановился» по сейвам, лежащим на самом Деке. Всё офлайн, только чтение.

Каждый читатель возвращает «сейв-подобный» словарь в формате хаба
({place, observed_at, progress{...}}) плюс свои готовые факты; дальше его рисует та же
логика hubcard.block_from_save / save_facts, что и карточки хаба. Поле считается
фактом, только если оно прочитано из файла, а не выведено догадкой.
"""
import base64, glob, hashlib, json, logging, os, shutil, struct, subprocess, time, zlib
import threading

from ui_i18n import date_text, t

HOME = "/home/deck"
STEAM = f"{HOME}/.local/share/Steam"
PFX = f"{STEAM}/steamapps/compatdata/{{appid}}/pfx/drive_c/users/steamuser"


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return None


def _date_ru(ts):
    return date_text(ts)

# ───────────── Inscryption (разбор из хаба, saves.parse_inscryption) ─────────────

def inscryption(data_dir):
    # 05.10: разбор Codex (ddsaves.inscryption); «Акт 2»/колода/зубы/жизни старого regex были из сюжетного забега
    out = _dd("inscryption", data_dir)
    if out:
        out.pop("_r", None)   # место/этап забега не доказаны — place пустой (Мод Кейси/«сюжет пройден» владельцу не нужны)
    return out

# ───────────── Разборы ddsaves (приёмка deep_dig 02.10.2026) ─────────────
# Та же копия, что в хабе (GameHub/ddsaves → py_modules/ddsaves, копирует deck_sync.py). Названия — только из данных
# игр; прежние таблицы по памяти (царства Odyssey вперемешку, «Плато Начала», «Деревня персиковых цветов») удалены.

_CURRENT = threading.local()   # only bind folders for the card this executor thread is reading
_LAST_REASONS = {}
_LAST_REASONS_LOCK = threading.Lock()
_LOG = logging.getLogger("continue.deck_saves")


def last_reason(slug):
    """Return the most recent empty-save diagnostic reason recorded for ``slug`` (or None)."""
    with _LAST_REASONS_LOCK:
        return _LAST_REASONS.get(slug)


def _record_empty_reason(slug, appid, reason):
    text = str(reason).strip() if reason else ""
    with _LAST_REASONS_LOCK:
        if text:
            _LAST_REASONS[slug] = text
        else:
            _LAST_REASONS.pop(slug, None)
    if text:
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


def _dd(slug, data_dir=None, sub=""):
    import reader_sandbox
    import save_picture
    appid = getattr(_CURRENT, "appid", None)
    r = reader_sandbox.read_card(slug, appid)   # None: публичная сборка без этого разбора
    if r is None:
        return None
    if r.get("error"):
        raise RuntimeError(r["error"])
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
            "facts": r.get("facts") or [], "sub": sub(r) if callable(sub) else sub,
            "detail": t("saved_on", date=_date_ru(observed)) if observed else "",
            "shot": save_picture.publish(r.get("save_picture"), r.get("source_path"), appid, data_dir), "_r": r}


def _plain(slug, sub=""):
    def reader(data_dir):
        out = _dd(slug, data_dir, sub)
        if out:
            out.pop("_r", None)
        return out
    reader.slug = slug
    return reader


hollow_knight = _plain("hollow_knight")
lego_harry_potter = _plain("lego_harry_potter", lambda r: (r.get("progress") or {}).get("part", ""))
enslaved = _plain("enslaved")  # сложность — в фактах, второй раз подзаголовком не дублируем
nine_sols = _plain("nine_sols")
# Приняты 03.10.2026 из deep_dig/codex (проверены на пошаговых чужих сейвах): прежний undertale брал «Руины»
# по диапазону номеров комнат (по памяти) — теперь комната из data.win игры.
undertale = _plain("undertale")
slay_the_spire = _plain("slay_the_spire")
little_nightmares = _plain("little_nightmares")
little_nightmares_2 = _plain("little_nightmares_2")
# 03.10.2026 вечер: ПК-игры (Big Picture на ПК берёт тот же READERS) и круги 3–4 Антигравити
spider_man_2 = _plain("spider_man_2")
reanimal = _plain("reanimal")
alan_wake = _plain("alan_wake")
nier_automata = _plain("nier_automata")
life_is_strange_2 = _plain("life_is_strange_2")
horizon_forbidden_west = _plain("horizon_forbidden_west")
expedition_33 = _plain("expedition_33")
until_dawn = _plain("until_dawn")
silent_hill_2 = _plain("silent_hill_2")
# круг 5 (04.10): новые игры на ПК (Hogwarts требует ooz — есть только в Python ПК; на Деке игры нет)
bleach_rebirth_of_souls = _plain("bleach_rebirth_of_souls")
it_takes_two = _plain("it_takes_two")
hogwarts_legacy = _plain("hogwarts_legacy")
life_is_strange_double_exposure = _plain("life_is_strange_double_exposure")
# 08.10: GoW Ragnarök из GameHub/gowsave.py — только доказанное (место/задание из заголовка, вороны, серебро, время)
god_of_war_ragnarok = _plain("god_of_war_ragnarok")
the_last_of_us_part_ii = _plain("the_last_of_us_part_ii")
sally_face = _plain("sally_face")
graveyard_keeper_2 = _plain("graveyard_keeper_2")
cult_of_the_lamb = _plain("cult_of_the_lamb")
# Разбор доказывает главу, но не место: заголовком становится глава (hubcard.block_from_save).
uncharted_lot = _plain("uncharted_lot")

from ddsaves import _common, hollow_knight as _dd_hk  # noqa: E402
HK_ZONES = _dd_hk.ZONES  # для _hk_tables_test: таблица Деки == данные игры


READERS = {
    367520: hollow_knight,
    2950340: lego_harry_potter,
    245280: enslaved,
    1809540: nine_sols,
    1092790: inscryption,
    391540: undertale,
    646570: slay_the_spire,
    424840: little_nightmares,
    2149010: little_nightmares,
    860510: little_nightmares_2,
    2651280: spider_man_2,
    2129530: reanimal,
    108710: alan_wake,
    524220: nier_automata,
    532210: life_is_strange_2,
    2420110: horizon_forbidden_west,
    1903340: expedition_33,
    2172010: until_dawn,
    2124490: silent_hill_2,
    1689620: bleach_rebirth_of_souls,
    1426210: it_takes_two,
    990080: hogwarts_legacy,
    1874000: life_is_strange_double_exposure,
    2322010: god_of_war_ragnarok,
    2531310: the_last_of_us_part_ii,
    1659420: uncharted_lot,
    541570: sally_face,
    4358690: graveyard_keeper_2,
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
    1313140: cult_of_the_lamb,
    1850570: _plain("death_stranding_dc"),
    362680: _plain("fran_bow"),
}


# Личные разборы владельца (не публикуются): лежат рядом, в публичной сборке файла нет.
try:
    from deck_saves_private import READERS as _PRIVATE  # noqa: E402
    READERS.update(_PRIVATE)
except ImportError:
    pass

# Реестр общий с личной сборкой, а в публичной нескольких модулей нет. Оставлять их нельзя: карточка обещала бы
# «сохранения не найдены» вместо «игра пока не поддержана» и не пускала бы к ней разбор сообщества.
_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ddsaves")
for _appid in [a for a, fn in READERS.items()
               if hasattr(fn, "slug") and not os.path.isfile(os.path.join(_SHIPPED, fn.slug + ".py"))]:
    del READERS[_appid]


def read(appid, data_dir, places=None):
    """`places`: where a copy that is not from Steam keeps its files (shortcut_places.find)."""
    with _common.own_places(places):
        return _read(appid, data_dir)


def _read(appid, data_dir):
    original_appid = appid
    try:
        appid = int(appid)
    except (TypeError, ValueError, OverflowError) as e:
        return {"error": f"{type(e).__name__}: {e}"}
    fn = READERS.get(appid)
    if not fn:
        import community_readers
        r = community_readers.read(original_appid, data_dir)
        if r is None:
            return None
        progress = dict(r.get("progress") or {})
        if r.get("objective"):
            progress["objective_desc"] = r["objective"]
        return {"save": {"place": r.get("place"), "observed_at": r.get("observed_at"), **_slot(r),
                         "progress": progress, "unproven": r.get("unproven", [])},
                "facts": r["facts"], "_r": r, "shot": None}
    previous = getattr(_CURRENT, "appid", None)
    _CURRENT.appid = appid
    try:
        return fn(data_dir)
    except Exception as e:  # битый сейв не должен ронять страницу игры
        return {"error": type(e).__name__ if isinstance(e, OSError) else f"{type(e).__name__}: {e}"}
    finally:
        _CURRENT.appid = previous
