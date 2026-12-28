"""Continue? for Steam Deck: the backend.

A card is what the saves on this device say (deck_saves) with the story time of HowLongToBeat and Steam's own local
files. Everything is read from disk, so it works offline; the network is needed once per game for the story time.
"""
import asyncio, glob, hashlib, html, json, math, os, re, ssl, time, urllib.request
import tempfile
import threading
import urllib.parse
from pathlib import Path

import decky  # type: ignore

import deck_saves
import hubcard
import standalone_media
import steam_local_facts
import ui_i18n
import tekken_wavu
import card_layout
import profile_sync
import scene_packs
import lan_sync
from sfw import has_verified_sfw_metadata, is_adult_game, is_sfw_hidden_cached, valid_appid
from hltb import HLTB
from resume_notes import ResumeNotes

DATA = decky.DECKY_PLUGIN_RUNTIME_DIR
if os.name != "nt":   # Bazzite: /home is a link to /var/home, and nothing in the data folder is read through links
    DATA = os.path.realpath(DATA)

_SH2_ICON_KEYS = frozenset({
    "icon_rel", "icon_hi",
    "drinks_icon_rel", "syringes_icon_rel",
    "radio_icon_rel", "flashlight_icon_rel",
})


def _sh2_strip_icons(obj):
    """Recursively remove filesystem icon paths from an sh2_dossier payload."""
    if isinstance(obj, dict):
        return {k: _sh2_strip_icons(v) for k, v in obj.items() if k not in _SH2_ICON_KEYS}
    if isinstance(obj, list):
        return [_sh2_strip_icons(item) for item in obj]
    return obj
DEFAULTS = {"card_details": "main", "library_tabs": False, "home_installed_first": True, "home_live": True, "home_music": True, "live_bg": "always", "hub_music": True, "game_bg": {}, "brightness_bar": True,
            "hide_launch_notice": True, "music_provider": "continue", "sfw_mode": False, "sfw_hidden_appids": [],
            "desktop_page": True, "desktop_video": True, "desktop_drive_filter": True, "desktop_drive": "",
            "desktop_tidy": False, "desktop_show_news": False, "desktop_show_dlc": False,
            "desktop_show_review": False, "desktop_show_community": False, "desktop_activity": "all",
            "tekken_wavu_enabled": False, "tekken_id": "", "ra_enabled": False, "trophy_sound_enabled": False, "trophy_toast_enabled": True,
            "community_catalog": False}
STANDALONE_DEFAULTS = {"library_tabs": False, "standalone": True, "preset": "light", "bg_source": "steam", "game_source": {},
                       "disk_limit_gb": 2, "youtube_consent": False, "recording_enabled": False,
                       "theme_music_consent": False, "home_music": False, "hub_music": False,
                       "home_installed_first": False, "hide_launch_notice": False, "music_provider": "auto",
                       "universal_steam_facts": True, "universal_screenshot": True,
                       "sfw_mode": False, "sfw_hidden_appids": [], "tekken_wavu_enabled": False, "tekken_id": "",
                       "ra_enabled": False, "trophy_sound_enabled": False, "trophy_toast_enabled": True,
                       "community_catalog": False}
BG_MODES = ("auto", "trailer", "gameplay", "image", "steam")
BG_SOURCES = ("steam", "youtube", "recording")

_cache_io_lock = threading.RLock()
_settings_io_lock = threading.RLock()


def _immutable(value):
    if isinstance(value, dict):
        return _FrozenDict((k, _immutable(v)) for k, v in value.items())
    if isinstance(value, list):
        return _FrozenList(_immutable(v) for v in value)
    return value


def _read_only(*args, **kwargs):
    raise TypeError("immutable about snapshot")


class _FrozenDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _read_only


class _FrozenList(list):
    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _read_only


def _read_json(path):
    last_err = None
    for attempt in range(5):
        try:
            with open(path, encoding="utf-8-sig") as stream:
                text = stream.read()
            if not text.strip():
                raise ValueError("Empty JSON file")
            value = json.loads(text)
            if not isinstance(value, dict):
                raise ValueError("Expected JSON object")
            return value
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.01 * (attempt + 1))
    if last_err is not None:
        raise last_err
    return {}


def _atomic_json(path, value):
    """A failed write keeps the last complete cache; unique temps avoid collisions."""
    path = os.fspath(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=1)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        last_err = None
        for attempt in range(8):
            try:
                os.replace(tmp, path)
                last_err = None
                break
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.015 * (attempt + 1))
        if last_err is not None:
            raise last_err
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _appid(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    if not re.fullmatch(r"[1-9][0-9]{0,9}", str(value)):
        return None
    result = int(value)
    return result if result <= 0xFFFFFFFF else None


class Plugin:
    _settings_lock = _settings_io_lock

    async def _main(self):
        self._stopping = False
        os.makedirs(DATA, exist_ok=True)
        if self._is_standalone():
            from public_game_assets import seed_game_icons
            try:
                seed_game_icons(os.path.join(self._plugin_dir(), "assets", "game_icons"), DATA)
            except (OSError, ValueError) as exc:      # a card without pictures is better than no card
                decky.logger.warning("Continue?: the pictures were not copied: %s", exc)
        self.hltb = HLTB(DATA)
        self._standalone_media = None
        self._standalone_lock = asyncio.Semaphore(1)
        self._hub = None
        self._hub_mtime = 0
        self._resume_notes = ResumeNotes(os.path.join(DATA, "resume_notes.json"))
        # Once, on 01.10.2026: a live background costs about 0.4 W and only on the page of a game (measured 3.1 against 2.7 W; it pauses
        # while a game runs), so the default became "always". A choice made by the player after that is left alone.
        with _settings_io_lock:
            s = self._get_settings()
            if getattr(self, "_settings_read_err", None) is None and not self._is_standalone() and not s.get("schema"):
                if s.get("live_bg") in (None, "ac"):
                    s["live_bg"] = "always"
                s["schema"] = 1
                self._write_settings(s)
        decky.logger.info("Continue?: started, data in %s", DATA)
        import reader_sandbox
        decky.logger.info("Continue?: reader sandbox %s", reader_sandbox.status())
        self._trophy_watcher = None
        self._sync_trophy_watcher(s)
        if getattr(self, "_settings_read_err", None) is None and s.get("community_catalog") is not True:
            import community_catalog
            community_catalog.clear(DATA)   # the file is what readers look at: off must mean gone

    def _is_trophy_event_sfw_hidden(self, appid, event):
        if isinstance(event, dict) and event.get("source") == "test":
            return False
        with _settings_io_lock:
            reader = getattr(self, "_settings_reader", None)
            read_err = None
            saved = None
            try:
                saved = reader(self._settings_path()) if reader is not None else _read_json(self._settings_path())
            except FileNotFoundError:
                saved = {}
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                read_err = exc
            except Exception as exc:
                read_err = exc
        if read_err is not None or not isinstance(saved, dict):
            cached = getattr(self, "_last_sfw_snapshot", None)
            if cached is None:
                return True
            if cached[0] is not True:
                return False
            if appid is None:
                return False
            return self._adult_game(appid, {"sfw_mode": True, "sfw_hidden_appids": list(cached[1])})
        if saved.get("sfw_mode") is not True:
            return False
        if appid is None:
            return False
        return self._adult_game(appid, saved)

    def _player(self):
        """What is remembered about a game belongs to the Steam account that is signed in."""
        import steam_account
        from ddsaves import _common
        return steam_account.tag(_common.steam_roots())

    def _trophy_userdata_dirs(self):
        sr_fn = getattr(self, "_steam_root", None)
        if not callable(sr_fn):
            return []
        try:
            sr = sr_fn()
            return [Path(sr) / "userdata"] if sr else []
        except Exception:
            return []

    def _shortcut_userdata_dirs(self):
        import non_steam_resolver
        merged = []
        seen = set()
        candidates = []
        if os.environ.get("CONTINUE_STEAM_USERDATA_DIR"):
            candidates.extend(non_steam_resolver._steam_userdata_dirs())
            candidates.extend(self._trophy_userdata_dirs())
        else:
            candidates.extend(self._trophy_userdata_dirs())
            candidates.extend(non_steam_resolver._steam_userdata_dirs())
        for cand in candidates:
            try:
                p = Path(cand)
                key = os.path.normcase(str(p))
            except Exception:
                continue
            if key not in seen:
                seen.add(key)
                merged.append(p)
        return merged or None

    def _sync_trophy_watcher(self, settings):
        try:
            import trophy_watcher
            want_toast = settings.get("trophy_toast_enabled", True) is not False
            want_sound = settings.get("trophy_sound_enabled") is True
            cur = getattr(self, "_trophy_watcher", None)
            if want_toast or want_sound:
                if cur is None:
                    cur = trophy_watcher.TrophyWatcher(
                        DATA,
                        sound_enabled=want_sound,
                        toast_enabled=want_toast,
                        settings_path=self._settings_path(),
                        is_hidden_fn=self._is_trophy_event_sfw_hidden,
                        userdata_dirs_fn=self._trophy_userdata_dirs,
                    )
                    self._trophy_watcher = cur
                else:
                    cur.configure(
                        sound_enabled=want_sound,
                        toast_enabled=want_toast,
                        is_hidden_fn=self._is_trophy_event_sfw_hidden,
                        userdata_dirs_fn=self._trophy_userdata_dirs,
                    )
                cur.set_game_running(getattr(self, "_trophy_game_running", False))
                cur.start()
            elif cur is not None:
                cur.stop()
                self._trophy_watcher = None
        except Exception:
            pass

    async def _unload(self):
        self._stopping = True
        manager = getattr(self, "_standalone_media", None)
        if manager is not None:
            manager.cancel()
        lan = getattr(self, "_lan_sync", None)
        if lan is not None:
            lan.stop()
        tw = getattr(self, "_trophy_watcher", None)
        if tw is not None:
            tw.stop()
            self._trophy_watcher = None
        for task in list(getattr(self, "_sfw_refresh_tasks", {}).values()):
            if not task.done():
                task.cancel()
        if hasattr(self, "_sfw_refresh_tasks"):
            self._sfw_refresh_tasks.clear()

    # ───── settings ─────
    def _settings_path(self):
        return os.path.join(DATA, "settings.json")

    @staticmethod
    def _plugin_dir():
        return os.path.dirname(os.path.abspath(__file__))

    @classmethod
    def _is_standalone(cls):
        pdir = cls._plugin_dir()
        if os.path.isfile(os.path.join(pdir, "RELEASE.json")):
            return True
        # Public Git / Decky Store builds lack RELEASE.json and must default to
        # standalone mode. Owner PC-hub mode activates only when an explicit
        # owner-only marker is present locally.
        owner_markers = (
            os.path.join(pdir, "OWNER_HUB_MODE"),
            os.path.join(pdir, "py_modules", "deck_saves_private.py"),
            os.path.join(pdir, "py_modules", "hub_saves.py"),
            os.path.join(DATA, "hub_cards.json"),
        )
        return not any(os.path.isfile(m) for m in owner_markers)

    def _media(self):
        manager = getattr(self, "_standalone_media", None)
        if manager is None:
            manager = standalone_media.MediaManager(DATA, self._plugin_dir(), allowed=self._media_work_allowed)
            self._standalone_media = manager
        return manager

    def _write_settings(self, settings):
        with _settings_io_lock:
            _atomic_json(self._settings_path(), settings)

    async def get_settings(self):
        return self._get_settings()

    def _get_settings(self):
        """Synchronous snapshot for settings transactions that must never yield."""
        self._settings_read_err = None
        with _settings_io_lock:
            reader = getattr(self, "_settings_reader", None)
            try:
                saved = reader(self._settings_path()) if reader is not None else _read_json(self._settings_path())
            except FileNotFoundError:
                saved = {}
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                self._settings_read_err = exc
                saved = {}
            except Exception as exc:
                self._settings_read_err = exc
                saved = {}
        if not isinstance(saved, dict):
            self._settings_read_err = ValueError("Expected JSON object in settings.json")
            saved = {}
        base = {**DEFAULTS, **STANDALONE_DEFAULTS} if self._is_standalone() else DEFAULTS
        settings = {**base, **saved}
        settings["sfw_mode"] = settings.get("sfw_mode") is True
        settings["tekken_wavu_enabled"] = settings.get("tekken_wavu_enabled") is True
        settings["tekken_id"] = tekken_wavu.normalize_polaris_id(settings.get("tekken_id")) or ""
        settings["ra_enabled"] = settings.get("ra_enabled") is True
        settings["community_catalog"] = settings.get("community_catalog") is True
        settings["trophy_sound_enabled"] = settings.get("trophy_sound_enabled") is True
        settings["trophy_toast_enabled"] = settings.get("trophy_toast_enabled", True) is not False
        try:
            import local_trophies
            ra_user, ra_key = local_trophies.load_ra_credentials(DATA)
            settings["ra_configured"] = bool(ra_user and ra_key)
        except Exception:
            settings["ra_configured"] = False
        hidden = settings.get("sfw_hidden_appids")
        settings["sfw_hidden_appids"] = [x for x in hidden[:10000] if valid_appid(x)] if isinstance(hidden, list) else []
        if self._settings_read_err is None:
            self._sfw_unverified_fail_closed = False
            self._last_sfw_snapshot = (settings["sfw_mode"], list(settings["sfw_hidden_appids"]))
        else:
            cached_sfw = getattr(self, "_last_sfw_snapshot", None)
            if cached_sfw is not None:
                settings["sfw_mode"] = cached_sfw[0]
                settings["sfw_hidden_appids"] = list(cached_sfw[1])
                self._sfw_unverified_fail_closed = False
            else:
                # Existing settings.json unreadable before any valid read: fail closed on SFW.
                settings["sfw_mode"] = True
                self._sfw_unverified_fail_closed = True
        if self._is_standalone():
            settings["standalone"] = True
            if settings.get("preset") not in standalone_media.PRESETS:
                settings["preset"] = "light"
            if settings.get("bg_source") not in BG_SOURCES:
                settings["bg_source"] = "steam"
            if settings.get("disk_limit_gb") not in (1, 2, 4, 8):
                settings["disk_limit_gb"] = 2
            for key in ("game_source", "game_bg"):
                if not isinstance(settings.get(key), dict):
                    settings[key] = {}
        else:
            settings.pop("standalone", None)
        return settings

    # ───── no startup movie: Steam has no switch of its own, so an empty local movie is put in its place ─────
    def _steam_root(self):
        from ddsaves._common import deck_home
        return str(deck_home() / ".local/share/Steam")

    def _theme_music_dir(self):
        """Game Theme Music plugin cache; lives under the Steam user's homebrew, not necessarily /home/deck."""
        from ddsaves._common import deck_home
        return str(deck_home() / "homebrew/data/SDH-GameThemeMusic/music")

    async def ensure_blank_movie(self):
        """Puts assets/gh_no_startup.webm (0.2 s of black) into config/uioverrides/movies of Steam. The setting wants
        /uioverrides/movies/gh_no_startup.webm, the way SteamClient.Customization.GetLocalStartupMovies names it."""
        import shutil
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "gh_no_startup.webm")
        dst_dir = os.path.join(self._steam_root(), "config", "uioverrides", "movies")
        try:
            os.makedirs(dst_dir, exist_ok=True)
            shutil.copyfile(src, os.path.join(dst_dir, "gh_no_startup.webm"))
            return True
        except OSError as e:
            decky.logger.warning("blank startup movie: %s", e)
            return False

    async def set_setting(self, key, value):
        wrote_ok = False
        with _settings_io_lock:
            s = self._get_settings()
            read_err = getattr(self, "_settings_read_err", None)
            if read_err is not None:
                decky.logger.warning("settings read error: %s", type(read_err).__name__)
                s["write_error"] = getattr(read_err, "strerror", None) or type(read_err).__name__
                return s
            if not self._valid_setting(key, value, self._is_standalone()):
                return s
            if key == "tekken_id":
                value = tekken_wavu.normalize_polaris_id(value) or ""
            had_key = key in s
            prev_val = s.get(key)
            s[key] = value
            try:
                self._write_settings(s)
                wrote_ok = True
            except OSError as e:
                if had_key:
                    s[key] = prev_val
                else:
                    s.pop(key, None)
                decky.logger.warning("settings: %s", type(e).__name__)
                s["write_error"] = e.strerror or type(e).__name__
        if wrote_ok and key in ("trophy_sound_enabled", "trophy_toast_enabled", "sfw_mode", "sfw_hidden_appids"):
            sync_tw = getattr(self, "_sync_trophy_watcher", None)
            if callable(sync_tw):
                sync_tw(s)
        if wrote_ok and key == "community_catalog" and value is False:
            import community_catalog
            community_catalog.clear(DATA)
        return s

    @staticmethod
    def _valid_setting(key, value, standalone):
        if not isinstance(key, str) or key == "standalone":
            return False
        if key == "card_details":
            return value in card_layout.DETAILS
        if key in ("tekken_wavu_enabled", "ra_enabled", "trophy_sound_enabled", "trophy_toast_enabled", "community_catalog"):
            return type(value) is bool
        if key == "tekken_id":
            return (isinstance(value, str) and len(value) <= 24
                    and (not value.strip() or tekken_wavu.normalize_polaris_id(value) is not None))
        booleans = {"library_tabs", "home_installed_first", "home_live", "home_music", "hub_music", "brightness_bar", "pdb_button", "pdb_tiles", "hide_launch_notice", "universal_steam_facts", "universal_screenshot", "sfw_mode", "launch_curtain", "desktop_page", "desktop_video", "desktop_drive_filter", "desktop_tidy", "desktop_show_news", "desktop_show_dlc", "desktop_show_review", "desktop_show_community"}
        if key == "desktop_drive":
            return isinstance(value, str) and re.fullmatch(r"(?:[A-Z]:)?", value) is not None
        if key == "sfw_hidden_appids":
            return isinstance(value, list) and len(value) <= 10000 and all(valid_appid(x) for x in value)
        if key in booleans or (standalone and key == "recording_enabled"):
            return type(value) is bool
        if key in {"youtube_consent", "theme_music_consent"}:
            # Enabling consent requires install_ytdlp(consent=True); revocation is allowed here.
            return standalone and value is False
        enums = {"live_bg": ("ac", "always", "off"), "music_provider": ("auto", "theme", "continue"),
                 "desktop_activity": ("all", "mine", "friends")}
        if standalone:
            enums.update({"preset": tuple(standalone_media.PRESETS), "bg_source": BG_SOURCES})
        if key in enums:
            return isinstance(value, str) and value in enums[key]
        if standalone and key == "disk_limit_gb":
            return type(value) is int and value in (1, 2, 4, 8)
        if standalone and key == "music_volume":
            return type(value) in (int, float) and 0 <= value <= 1
        if key == "game_bg" or (standalone and key == "game_source"):
            modes = BG_MODES if key == "game_bg" else BG_SOURCES
            return (isinstance(value, dict) and len(value) <= 10000
                    and all(isinstance(appid, str) and re.fullmatch(r"[1-9][0-9]{0,9}", appid)
                            and int(appid) <= 0xFFFFFFFF and isinstance(mode, str)
                            and (mode in modes or key == "game_bg" and scene_packs.valid_mode(mode))
                            for appid, mode in value.items()))
        if key == "startup_movie_prev":
            return (isinstance(value, dict) and set(value) == {"id", "path", "shuffle"}
                    and isinstance(value["id"], str) and re.fullmatch(r"[0-9]{1,20}", value["id"])
                    and isinstance(value["path"], str) and len(value["path"]) <= 4096
                    and type(value["shuffle"]) is bool)
        return False

    async def set_game_bg(self, appid, mode):
        """Background of one game: auto | trailer | gameplay | image | steam (Steam's own cover) | scene:<pack>[/<scene>]. auto follows the general setting."""
        appid = _appid(appid)
        if appid is None or not (mode in BG_MODES or scene_packs.valid_mode(mode)):
            return None
        cache = await self._about_cache_async()
        with _settings_io_lock:
            s = self._get_settings()
            read_err = getattr(self, "_settings_read_err", None)
            if read_err is not None:
                decky.logger.warning("game background settings read error: %s", type(read_err).__name__)
                return None
            if self._sfw_hidden(appid, s, cache):
                return None
            m = dict(s.get("game_bg") or {})
            if mode == "auto":
                m.pop(str(appid), None)
            else:
                m[str(appid)] = mode
            s["game_bg"] = m
            try:
                self._write_settings(s)
            except OSError as e:
                decky.logger.warning("game background setting: %s", e)
                return None
        return mode

    async def set_game_source(self, appid, source):
        """Select Steam / YouTube / Background Recording for one game (public release only)."""
        appid = _appid(appid)
        if appid is None or not self._is_standalone() or source not in BG_SOURCES:
            return None
        cache = await self._about_cache_async()
        with _settings_io_lock:
            settings = self._get_settings()
            read_err = getattr(self, "_settings_read_err", None)
            if read_err is not None:
                decky.logger.warning("game source settings read error: %s", type(read_err).__name__)
                return None
            if self._sfw_hidden(appid, settings, cache):
                return None
            selected = dict(settings.get("game_source") or {})
            if source == settings.get("bg_source", "steam"):
                selected.pop(str(int(appid)), None)
            else:
                selected[str(int(appid))] = source
            settings["game_source"] = selected
            try:
                self._write_settings(settings)
            except OSError as e:
                decky.logger.warning("game source setting: %s", e)
                return None
        return source

    # ───── what the game is about (Steam store, kept on disk: works offline) ─────
    def _about_path(self):
        return os.path.join(DATA, "about.json")

    def _about_cache(self):
        with _cache_io_lock:
            try:
                path = self._about_path()
                st = os.stat(path)
                key = (os.path.realpath(path), st.st_dev, st.st_ino, st.st_ctime_ns, st.st_mtime_ns, st.st_size)
                cached = getattr(self, "_about_snapshot", None)
                if cached is not None and cached[0] == key:
                    return cached[1]
                snapshot = _immutable(_read_json(path))
                after = os.stat(path)
                if (after.st_dev, after.st_ino, after.st_ctime_ns, after.st_mtime_ns, after.st_size) != key[1:]:
                    raise OSError("about changed during read")
                by_app = {}
                for row_key, row in snapshot.items():
                    by_app.setdefault(row_key.split(":", 1)[0], []).append(row)
                self._about_snapshot = (key, snapshot, {aid: tuple(rows) for aid, rows in by_app.items()})
                return snapshot
            except Exception:
                self._about_snapshot = None
                return _FrozenDict()

    async def _about_cache_async(self):
        # Both cold reads and permission-retry sleeps stay off the event loop.
        return await asyncio.get_running_loop().run_in_executor(None, self._about_cache)

    async def _adult_game_async(self, appid, settings):
        return await asyncio.get_running_loop().run_in_executor(None, self._adult_game, appid, settings)

    def _save_about(self, key, row):
        with _cache_io_lock:
            cache = dict(self._about_cache())
            cache[key] = row
            _atomic_json(self._about_path(), cache)
            self._about_snapshot = None

    def _adult_game(self, appid, settings, cache=None):
        if getattr(self, "_sfw_unverified_fail_closed", False):
            return True
        if is_adult_game(appid, {}, settings):
            return True
        cache = self._about_cache() if cache is None else cache
        # Classifications are language-independent; consult every cached locale.
        snapshot = getattr(self, "_about_snapshot", None)
        if snapshot is not None and snapshot[1] is cache:
            return any(is_adult_game(appid, row, settings) for row in snapshot[2].get(str(appid), ()))
        return any(is_adult_game(appid, row, settings) for key, row in cache.items()
                   if key == str(appid) or key.startswith(str(appid) + ":"))

    def _sfw_hidden(self, appid, settings, cache=None):
        if not isinstance(settings, dict) or settings.get("sfw_mode") is not True:
            return False
        if getattr(self, "_sfw_unverified_fail_closed", False):
            return True
        return is_sfw_hidden_cached(appid, self._about_cache() if cache is None else cache, settings, require_verified=True)

    async def _sfw_hidden_async(self, appid, settings):
        return await asyncio.get_running_loop().run_in_executor(None, self._sfw_hidden, appid, settings)

    def _has_verified_about_sfw(self, appid):
        return has_verified_sfw_metadata(appid, self._about_cache())

    async def _sfw_hidden_verified(self, appid, settings):
        if not isinstance(settings, dict) or settings.get("sfw_mode") is not True:
            return False
        if await self._adult_game_async(appid, settings):
            return True
        aid = _appid(appid)
        if aid is None or aid >= 0x80000000:
            return False
        if has_verified_sfw_metadata(aid, await self._about_cache_async()):
            return False
        raw_about = await self._get_about_raw(aid)
        if not isinstance(raw_about, dict):
            return True
        if is_adult_game(aid, raw_about, settings):
            return True
        if not (isinstance(raw_about.get("content_descriptors"), dict) or isinstance(raw_about.get("is_adult"), bool)):
            return True
        return False

    def _filter_sfw_music(self, files, settings):
        if not isinstance(settings, dict) or settings.get("sfw_mode") is not True:
            return files
        if getattr(self, "_sfw_unverified_fail_closed", False):
            return {}
        cache = self._about_cache()
        return {appid: path for appid, path in files.items() if not is_sfw_hidden_cached(appid, cache, settings, require_verified=True)}

    @staticmethod
    def _ssl():
        try:  # Decky's Python has no system certificates: take certifi, else the bundle or the store of the system
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:
            cafile = "/etc/ssl/certs/ca-certificates.crt"
            return ssl.create_default_context(cafile=cafile if os.path.isfile(cafile) else None)

    @staticmethod
    def _fetch_about(appid, language="ru"):
        store_language = {
            "ru": "russian",
            "uk": "ukrainian",
            "en": "english",
            "de": "german",
            "es": "spanish",
            "pt-br": "brazilian",
            "zh-cn": "schinese",
        }.get(language, "english")
        url = (f"https://store.steampowered.com/api/appdetails?appids={appid}&l={store_language}"
               "&filters=basic,genres,developers,release_date,content_descriptors")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        ctx = Plugin._ssl()
        with urllib.request.urlopen(req, timeout=8, context=ctx) as response:
            d = json.loads(response.read(1024 * 1024 + 1).decode("utf-8"))
        node = (d.get(str(appid)) or {})
        if not node.get("success"):
            return {"none": True}
        x = node.get("data") or {}
        short = re.sub(r"<[^>]+>", " ", html.unescape(x.get("short_description") or ""))
        short = re.sub(r"\s+", " ", short).strip()
        year = re.search(r"(19|20)\d\d", (x.get("release_date") or {}).get("date") or "")
        return {"short": short, "genres": [g["description"] for g in (x.get("genres") or [])][:3],
                "dev": (x.get("developers") or [""])[0], "year": year.group(0) if year else "",
                "content_descriptors": x.get("content_descriptors") or {},
                "is_adult": is_adult_game(appid, x, {})}

    # ───── ProtonDB: how well a game runs on Linux, kept for 3 days ─────
    _pdb, _pdb_lock = None, None

    async def get_protondb(self, appid):
        """{"tier": platinum|gold|silver|bronze|borked|pending|native|None, "trending", "best", "total", "confidence"}.
        tier=None: no reports. None for non-Steam shortcuts (appid ≥ 2^31)."""
        appid = _appid(appid)
        if appid is None or appid >= 0x80000000:
            return None
        settings = await self.get_settings()
        if await self._sfw_hidden_verified(appid, settings):
            return None
        path = os.path.join(DATA, "protondb.json")
        if Plugin._pdb is None:
            try:
                with open(path, encoding="utf-8") as f:
                    Plugin._pdb = json.load(f)
            except (OSError, ValueError):
                Plugin._pdb = {}
        c = Plugin._pdb.get(str(appid))
        if c and time.time() - c.get("at", 0) < 3 * 86400:
            return c.get("v")
        try:
            v = await asyncio.get_running_loop().run_in_executor(None, self._fetch_protondb, appid)
        except Exception as e:
            decky.logger.info("ProtonDB %s: %s", appid, e)
            return c.get("v") if c else None  # no network: an old answer is better than none
        if self._pdb_lock is None:
            self._pdb_lock = asyncio.Lock()
        async with self._pdb_lock:
            Plugin._pdb[str(appid)] = {"at": time.time(), "v": v}
            try:
                _atomic_json(path, Plugin._pdb)
            except OSError:
                pass
        return v

    @staticmethod
    def _fetch_protondb(appid):
        url = f"https://www.protondb.com/api/v1/reports/summaries/{appid}.json"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 GameHubDeck"})
        ctx = Plugin._ssl()
        try:
            with urllib.request.urlopen(req, timeout=8, context=ctx) as response:
                d = json.loads(response.read(1024 * 1024 + 1).decode("utf-8"))
        except urllib.error.HTTPError as e:
            code = e.code
            try:
                if code == 404:  # no reports
                    return {"tier": None}
                raise
            finally:
                e.close()
        return {"tier": d.get("tier"), "trending": d.get("trendingTier"), "best": d.get("bestReportedTier"),
                "total": d.get("total"), "confidence": d.get("confidence")}

    # ───── translation of English descriptions: only a PC of the owner can do it ─────
    # The Deck writes down in about_need.json what has no translation; the PC translates it and brings about_ru.json back. The service of
    # the PC overrides _translate and translates at once.
    @staticmethod
    def _is_english(text):
        letters = [c for c in text or "" if c.isalpha()]
        if len(letters) < 20:
            return False
        return sum(1 for c in letters if "а" <= c.lower() <= "я" or c in "ёЁ") < 0.3 * len(letters)

    def _translate(self, appid, text):
        """The translation out of about_ru.json; without one, note it for the PC and return None."""
        src = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
        try:
            got = _read_json(os.path.join(DATA, "about_ru.json")).get(appid)
            if got and got.get("src") == src:
                return got["ru"]
        except Exception:
            pass
        try:
            need_p = os.path.join(DATA, "about_need.json")
            with _cache_io_lock:
                need = _read_json(need_p) if os.path.exists(need_p) else {}
                if need.get(appid) != text:
                    need[appid] = text
                    _atomic_json(need_p, need)
        except Exception:
            pass
        return None

    def _with_ru(self, appid, got):
        if not got or got.get("none") or not self._is_english(got.get("short", "")):
            return got
        ru = self._translate(appid, got["short"])
        return {**got, "short": ru, "translated": True} if ru else got

    @staticmethod
    def _is_non_cjk(text):
        letters = [c for c in text or "" if c.isalpha()]
        if len(letters) < 20:
            return False
        return sum(1 for c in letters if "\u4e00" <= c <= "\u9fff") < 0.1 * len(letters)

    async def get_about(self, appid):
        parsed_appid = _appid(appid)
        if parsed_appid is None:
            return None
        settings = await self.get_settings()
        if settings.get("sfw_mode") is True and await self._adult_game_async(parsed_appid, settings):
            return None
        r = await self._get_about_raw(parsed_appid)
        if settings.get("sfw_mode") is True:
            if (not isinstance(r, dict) or is_adult_game(parsed_appid, r, settings)
                    or not (isinstance(r.get("content_descriptors"), dict) or isinstance(r.get("is_adult"), bool))):
                return None
        if self._is_standalone():
            # Public builds have no owner's PC translation queue.  Steam's own
            # localized text is shown as-is; an English fallback is marked so
            # the frontend can say that it is the original description.
            cur_lang = ui_i18n.lang()
            short = (r or {}).get("short", "")
            if r and ((cur_lang in ("ru", "uk") and self._is_english(short))
                      or (cur_lang == "zh-cn" and self._is_non_cjk(short))):
                r = {**r, "original_language": True, "translated": False}
            return r
        # The existing PC-assisted English -> Russian translation is part of
        # the owner's Russian UI.  Other languages use Steam's own localized
        # description and must never inherit a Russian translation/cache row.
        if ui_i18n.lang() == "ru" and r and self._is_english(r.get("short", "")):
            appid = str(int(appid))
            r = await asyncio.get_running_loop().run_in_executor(None, self._with_ru, appid, r)
        return r

    async def _get_about_raw(self, appid):
        parsed_appid = _appid(appid)
        if parsed_appid is None:
            return None
        appid = str(parsed_appid)
        hub = {} if self._is_standalone() else (self._hub_index().get("cards") or {}).get(appid) or {}
        if hub.get("about"):  # non-Steam games: the description comes from the card, the Steam store does not know them
            return {"short": hub["about"]}
        if int(appid) >= 0x80000000:
            return None
        language = ui_i18n.lang()
        cache = await self._about_cache_async()
        # Keep the legacy key for Russian so the owner's populated offline
        # cache remains byte-for-byte usable.  New languages have separate
        # entries because about.json used to contain Russian only.
        cache_key = appid if language == "ru" else f"{appid}:{language}"
        got = cache.get(cache_key)
        # Upgrade pre-SFW successful cache rows once; keep them as offline fallback.
        if got and ((not got.get("none") and "content_descriptors" in got)
                    or got.get("none") and time.time() - got.get("ts", 0) < 3 * 86400):
            return None if got.get("none") else got
        try:
            got = await asyncio.get_running_loop().run_in_executor(None, self._fetch_about, appid, language)
        except Exception as e:
            decky.logger.warning("about %s: %s", appid, e)
            return None if not got or got.get("none") else got
        got["ts"] = time.time()
        try:
            await asyncio.get_running_loop().run_in_executor(None, self._save_about, cache_key, got)
        except OSError:
            pass
        return None if got.get("none") else got

    # ───── data prepared on the PC ─────
    def _hub_index(self):
        p = os.path.join(DATA, "hub_cards.json")
        try:
            m = os.path.getmtime(p)
        except OSError:
            return {"cards": {}, "synced_at": None}
        if m != self._hub_mtime:
            try:
                self._hub = _read_json(p)
                self._hub_mtime = m
            except (OSError, ValueError, TypeError):
                return {"cards": {}, "synced_at": None}
        return self._hub

    async def get_status(self):
        idx = {"cards": {}, "synced_at": None} if self._is_standalone() else self._hub_index()
        hltb = getattr(self, "hltb", None)
        base = {"synced_at": idx.get("synced_at"), "hub_cards": len(idx.get("cards") or {}),
                "hltb_cached": sum(1 for v in getattr(hltb, "cache", {}).values() if v.get("main")),
                "deck_readers": sorted(deck_saves.READERS), "standalone": self._is_standalone()}
        if self._is_standalone():
            media = await asyncio.get_running_loop().run_in_executor(None, self._media().status)
            # QAM never initiates save discovery. Only card reads establish known
            # results; unvisited, timed-out and failed readers remain unknown.
            player = self._player()
            known = [has for (_, who, _), has in getattr(self, "_known_card_saves", {}).items() if who == player]
            base.update({"save_games": sum(known) if known else None,
                         "save_games_state": "partial" if known else "unknown",
                         "cached_backgrounds": media["cached_backgrounds"], "media": media})
        return base

    async def get_aliases(self):
        """A shortcut of this device → the copy of the same game on the PC (for the streaming button)."""
        out = {}
        if self._is_standalone():
            return out
        for appid, c in (self._hub_index().get("cards") or {}).items():
            if c.get("alias_of"):
                out[str(c["alias_of"])] = int(appid)
        return out

    async def get_music_map(self):
        """appid -> id of the track (for Game Theme Music)."""
        if self._is_standalone():
            return {}
        out = {}
        for appid, c in (self._hub_index().get("cards") or {}).items():
            tid = (c.get("media") or {}).get("theme_id")
            if (isinstance(tid, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", tid)
                    and glob.glob(f"{self._theme_music_dir()}/{glob.escape(tid)}.*")):
                out[appid] = tid
        return await asyncio.get_running_loop().run_in_executor(None, self._filter_sfw_music, out, await self.get_settings())

    async def get_music_files(self):
        """appid -> theme file in data/SDH-GameThemeMusic/music (the home screen plays it without Game Theme Music)."""
        if self._is_standalone():
            files = await asyncio.get_running_loop().run_in_executor(None, self._media().music_files)
            return await asyncio.get_running_loop().run_in_executor(None, self._filter_sfw_music, files, await self.get_settings())
        out = {}
        for appid, tid in (await self.get_music_map()).items():
            f = sorted(glob.glob(f"{self._theme_music_dir()}/{glob.escape(tid)}.*"))
            if f:
                out[appid] = os.path.basename(f[0])
        return out

    # ───── the card ─────
    _icons, _icons_mt = {}, 0.0

    def _icon_map(self):
        """icons/manifest.json: {appid: {id of a fact: "<appid>/<file>"}}."""
        p = os.path.join(DATA, "icons", "manifest.json")
        try:
            mt = os.path.getmtime(p)
        except OSError:
            return {}
        if mt != Plugin._icons_mt:
            try:
                with open(p, encoding="utf-8") as f:
                    Plugin._icons = json.load(f)
                Plugin._icons_mt = mt
            except (OSError, ValueError):
                return Plugin._icons
        return Plugin._icons

    def _apply_icons(self, card, ids):
        """The pictures of this game for its facts: icon = "img:icons/...". Without one the drawn glyph stays."""
        manifest = self._icon_map()
        maps = [manifest[str(i)] for i in ids if manifest.get(str(i))]
        if not maps:
            return

        def pick(fact_id, picture=None):
            # A fact may name the picture of its value: a Blue Deck has a card back of its own.
            root = os.path.realpath(os.path.join(DATA, "icons"))
            for rows in maps:
                rel = rows.get(picture) or rows.get(fact_id)
                if not isinstance(rel, str) or ".." in rel.replace("\\", "/").split("/"):
                    continue
                path = os.path.realpath(os.path.join(root, rel))
                try:
                    inside = os.path.commonpath((root, path)) == root
                except ValueError:
                    inside = False
                if inside and os.path.isfile(path):
                    return "img:icons/%s?v=%d" % (rel.replace("\\", "/"), os.path.getmtime(path))
            return None

        def resolve_rel(rel):
            """A picture that lies beside the table of its reader: "ddsaves/data/<folder>/<file>"."""
            from pathlib import Path
            from public_game_assets import renew_once
            parts = rel.split("/") if isinstance(rel, str) else []
            if (parts[:2] != ["ddsaves", "data"] or len(parts) < 3 or any(part in ("", ".", "..") for part in parts)
                    or "\\" in rel or not rel.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".svg")) or not hasattr(self, "_plugin_dir")):
                return None
            source = Path(self._plugin_dir(), "py_modules", *parts)
            copy = Path(DATA, "icons", "_ddsaves", *parts[2:])
            try:
                renew_once(source, copy, DATA)
                return "img:icons/_ddsaves/%s?v=%d" % ("/".join(parts[2:]), copy.stat().st_mtime)
            except OSError:
                return None

        def resolve_person(p, prefix_person=False):
            p = dict(p)
            rel = p.pop("icon_rel", None)
            if prefix_person:
                icon = pick("person:" + str(p.get("key")))
            else:
                icon = pick(p.get("key"))
            if not icon and rel:
                icon = resolve_rel(rel)
            if icon:
                p["icon"] = icon
            return p

        facts = []
        for f in card.get("facts") or []:
            img = pick(f.get("id"), f.get("picture"))
            f = dict(f, icon=img) if img else f
            if f.get("people"):   # portraits
                f = dict(f, people=[resolve_person(p, prefix_person=True) for p in f["people"]])
            if f.get("groups"):   # rows of counters, things and achievements
                f = dict(f, groups=[dict(g, people=[resolve_person(p) for p in g.get("people") or []])
                                    for g in f["groups"]])
            facts.append(f)
        card["facts"] = facts
        ach = pick("achievements")
        if ach:
            card["ach_icon"] = ach

    # ───── language of the names out of the games: ddsaves reads CONTINUE_LANG; without a line in it English, then Russian ─────
    STEAM_LANGS = {
        "russian": "ru", "ukrainian": "uk", "english": "en",
        "german": "de", "deutsch": "de",
        "spanish": "es", "latam": "es",
        "brazilian": "pt-br", "portuguese": "pt-br", "pt-br": "pt-br", "pt_br": "pt-br",
        "schinese": "zh-cn", "tchinese": "zh-cn", "zh-cn": "zh-cn", "zh_cn": "zh-cn", "zh-hans": "zh-cn",
    }

    async def set_lang(self, steam_lang):
        """The frontend sends the language of Steam ("russian", "german", …) or a code like "pt-BR"."""
        v = str(steam_lang or "").strip().lower().replace("_", "-")
        code = (
            self.STEAM_LANGS.get(v)
            or {"ru": "ru", "uk": "uk", "en": "en", "de": "de", "es": "es", "pt": "pt-br", "zh": "zh-cn"}.get(v[:2])
            or "en"
        )
        os.environ["CONTINUE_LANG"] = code
        return code

    async def _read_card_save(self, save_id, places=None):
        # At most two outstanding executor jobs. A UI deadline never queues an
        # unbounded series of threads; a late result is consumed on the next poll.
        jobs = getattr(self, "_card_save_jobs", None)
        if jobs is None:
            jobs = self._card_save_jobs = {}
        # A copy that is not from Steam has its own save, and so does every Steam account.
        game = (save_id, self._player(), repr(places) if places else "")
        key = (game, ui_i18n.lang())
        for old in list(jobs):
            if old != key and jobs[old].done():
                jobs.pop(old)
        job = jobs.get(key)
        if job is None:
            if len(jobs) >= 2:
                return {"error": "reader_busy"}
            job = asyncio.get_running_loop().run_in_executor(None, deck_saves.read, save_id, DATA, places)
            job.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            jobs[key] = job
        try:
            result = await asyncio.wait_for(asyncio.shield(job), 2.0)
            if result is None or (isinstance(result, dict) and not result.get("error")):
                known = getattr(self, "_known_card_saves", None)
                if known is None:
                    known = self._known_card_saves = {}
                # Bound summary memory even when opening many non-Steam shortcuts.
                if len(known) >= 512 and game not in known:
                    known.pop(next(iter(known)))
                known[game] = bool(result and result.get("save"))
            return result
        except Exception:
            return {"error": "reader_unavailable"}
        finally:
            if job.done() and jobs.get(key) is job:
                jobs.pop(key)

    async def _tekken_card(self, settings, force=False):
        if getattr(self, '_stopping', False) or not tekken_wavu.permitted(1778820, settings):
            return None
        # One job per plugin, including manual refresh; no queued thread pileup.
        job = getattr(self, "_tekken_wavu_job", None)
        identity = settings["tekken_id"]
        if job is None or job.done():
            def consent():
                try:
                    current = _read_json(self._settings_path())
                    return (not getattr(self, '_stopping', False) and tekken_wavu.permitted(1778820, current)
                            and tekken_wavu.normalize_polaris_id(current.get("tekken_id")) == identity)
                except Exception:
                    return False
            language = ui_i18n.lang()
            job = asyncio.get_running_loop().run_in_executor(
                None, lambda: tekken_wavu.build_tekken_card(
                    1778820, settings, DATA, language, force=force, consent_check=consent))
            self._tekken_wavu_job = job
            self._tekken_wavu_identity = identity
        try:
            result = await asyncio.wait_for(asyncio.shield(job), 26 if force else 0.2)
        except Exception:
            return None
        current = await self.get_settings()
        if (not tekken_wavu.permitted(1778820, current) or current["tekken_id"] != identity
                or getattr(self, "_tekken_wavu_identity", None) != identity):
            return None
        return result

    async def refresh_tekken_wavu(self):
        """Explicit refresh shares consent checks and a minimum retry interval."""
        card = await self._tekken_card(await self.get_settings(), force=True)
        return {"ok": bool(card), "stale": bool(card and card.get("stale"))}

    async def get_card(self, appid, name=""):
        import card_layout
        _appid_fn = globals().get("_appid")
        if callable(_appid_fn):
            aid = _appid_fn(appid)
        elif isinstance(appid, bool):
            aid = None
        else:
            try:
                aid = int(appid)
            except (TypeError, ValueError, OverflowError):
                aid = None
        if aid is None:
            raise ValueError("Invalid appid")
        appid = aid
        settings = await self.get_settings()
        about_snapshot = await self._about_cache_async()
        adult = self._adult_game(appid, settings, about_snapshot)
        _sfw_fn = getattr(self, "_sfw_hidden", None)
        if await asyncio.get_running_loop().run_in_executor(None, _sfw_fn, appid, settings) if callable(_sfw_fn) else (settings.get("sfw_mode") is True and adult):
            return {"appid": appid, "name": name, "block": None, "facts": [], "media": {},
                    "sfw_hidden": True, "adult_game": bool(adult),
                    "sfw_pending": not adult, "bg_mode": "steam",
                    "standalone": self._is_standalone()}
        hub = None if self._is_standalone() else (self._hub_index().get("cards") or {}).get(str(appid))
        save_id = int((hub or {}).get("alias_of") or appid)  # a copy from the PC has the same save as the shortcut of its own
        shortcut_info = None
        user_link = None
        try:
            import non_steam_resolver
            user_link = non_steam_resolver.load_user_links(DATA).get(str(appid))
        except Exception:
            user_link = None
        if save_id not in deck_saves.READERS or user_link:
            try:
                import non_steam_resolver
                shortcut_info = await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda: non_steam_resolver.resolve_shortcut(
                        appid,
                        name=name or (hub or {}).get("name") or "",
                        data_dir=DATA,
                        known_reader_appids=set(deck_saves.READERS),
                        userdata_dirs=self._shortcut_userdata_dirs(),
                    ),
                )
                if save_id not in deck_saves.READERS and shortcut_info.get("matched_reader_appid"):
                    save_id = int(shortcut_info["matched_reader_appid"])
                elif user_link and user_link.get("reader_appid") and shortcut_info.get("matched_reader_appid"):
                    save_id = int(shortcut_info["matched_reader_appid"])
            except Exception:
                shortcut_info = None
        if settings.get("community_catalog") is True:
            import community_catalog
            if save_id not in deck_saves.READERS and shortcut_info and shortcut_info.get("is_non_steam") and not shortcut_info.get("emulator"):
                save_id = community_catalog.match(shortcut_info.get("display_name"), DATA) or save_id
                self._catalog_copies = {appid: save_id}   # whose definition reads the page that is open
            if community_catalog.due(DATA):
                self._refresh_catalog()   # in the background; this card never waits for the network
        places = None
        if shortcut_info and shortcut_info.get("is_non_steam") and not shortcut_info.get("emulator"):
            import shortcut_places
            places = await asyncio.get_running_loop().run_in_executor(
                None, shortcut_places.find, appid, self._shortcut_userdata_dirs())
        local = await self._read_card_save(save_id, places)
        if local is None and shortcut_info and shortcut_info.get("emulator"):
            try:
                import emulator_saves
                local = await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda: emulator_saves.read_emulator_save(
                        shortcut_info["emulator"],
                        title_id=shortcut_info.get("title_id"),
                        display_name=shortcut_info.get("display_name") or name or "",
                        data_dir=DATA,
                    ),
                )
            except Exception:
                local = None
        card = {"appid": appid, "name": name or (hub or {}).get("name"), "block": None, "facts": [],
                "media": dict((hub or {}).get("media") or {}), "accent": (hub or {}).get("accent"), "source": None,
                "adult_game": adult}
        if self._is_standalone():
            from game_visuals import adaptive_game_visual, game_visual
            vis = game_visual(os.path.join(self._plugin_dir(), "assets"), appid)
            if not vis:
                _about_row = None
                try:
                    _ac = about_snapshot
                    _lang_k = ui_i18n.lang()
                    _s_aid = str(appid)
                    _about_row = (
                        _ac.get(_s_aid if _lang_k == "ru" else f"{_s_aid}:{_lang_k}")
                        or _ac.get(f"{_s_aid}:en")
                        or _ac.get(_s_aid)
                    )
                except Exception:
                    _about_row = None
                vis = adaptive_game_visual(appid, name=card.get("name") or "", about=_about_row)
            card["visual"] = vis
            media = await asyncio.get_running_loop().run_in_executor(None, self._media().media_for, appid, settings)
            card["media"].update(media)
            card["standalone"] = True
            card["bg_source"] = str((settings.get("game_source") or {}).get(str(appid))
                                    or settings.get("bg_source") or "steam")
        hub_block = (hub or {}).get("block")
        local_block = None
        if local and not local.get("error"):
            local_block = hubcard.block_from_save(local["save"])
            if local_block:
                if local.get("sub") and not local_block.get("sub"):
                    local_block["sub"] = local["sub"]
                if local.get("detail") and not local_block.get("detail"):
                    local_block["detail"] = local["detail"]
                local_block["source"] = "deck"
            if local.get("shot"):
                card["media"]["shot"] = local["shot"]
        # whose block comes first: the save on the Deck when it is newer than the one the PC saw
        hub_t = float((hub_block or {}).get("observed_at") or 0)
        loc_t = float((local or {}).get("save", {}).get("observed_at") or 0) if local and not local.get("error") else 0
        if local_block and (not hub_block or loc_t >= hub_t):
            card["block"], card["facts"], card["source"] = local_block, local.get("facts") or [], "deck"
            if hub_block and hub_block.get("title") == local_block.get("title") and not local_block.get("detail"):
                local_block["detail"] = hub_block.get("detail")  # the same place: do not lose the explanation from the PC
        elif hub_block:
            card["block"], card["facts"], card["source"] = hub_block, (local.get("facts") if local and local.get("facts") else hub.get("facts")) or [], "hub"
        elif local and not local.get("error") and (local.get("facts") or local.get("detail")):
            card["facts"], card["source"] = local.get("facts") or [], "deck"
            if local.get("detail"):  # there is a save, but its place is not known: that is not "Not started yet"
                card["block"] = {"kicker": ui_i18n.t("has_save"), "title": "", "sub": local.get("sub") or "", "detail": local["detail"], "source": "deck"}
        if local and local.get("error"):
            card["deck_error"] = deck_saves.safe_diagnostic(local["error"])
        if appid == 1778820 and not card["source"] and not card["block"] and not card["facts"]:
            ranked = await self._tekken_card(settings)
            if ranked:
                card.update(ranked)
        # Achievements and media do not establish save-reader success.
        import community_readers
        card["progress_state"] = (
            "ready" if card["source"] or (local and local.get("save")) else
            "reader_error" if local and local.get("error") else
            "no_save" if save_id in deck_saves.READERS or community_readers.has_reader(save_id, DATA) else "unsupported")
        self._apply_icons(card, (save_id, appid, deck_saves.EDITION_OF.get(save_id)))
        hltb = getattr(self, "hltb", None)
        try:
            cached_hltb = hltb.cached(appid) if hltb else None
        except Exception:
            cached_hltb = None
        card["hltb"] = cached_hltb or (hub or {}).get("hltb")
        card["bg_mode"] = (settings.get("game_bg") or {}).get(str(appid), "auto")
        packs = scene_packs.media(DATA, appid, ui_i18n.lang())
        if packs:
            card["media"] = {**(card.get("media") or {}), "scene_packs": packs}
        try:
            notes = getattr(self, "_resume_notes", None) or ResumeNotes(os.path.join(DATA, "resume_notes.json"))
            entry = notes.get_entry(str(appid))
            card["note"] = entry["note"] or None
            card["controls"] = entry["controls"] or None
        except Exception:
            pass
        if settings.get("universal_steam_facts", True):
            try:
                ud_dirs = self._shortcut_userdata_dirs()
                ufacts = await asyncio.get_running_loop().run_in_executor(
                    None, lambda: steam_local_facts.get_facts(appid, extra_userdata=ud_dirs))
                universal = {}
                if ufacts.get("last_played_ts"):
                    universal["last_played_ts"] = ufacts["last_played_ts"]
                    universal["last_played_text"] = steam_local_facts.format_relative_time(ufacts["last_played_ts"])
                if ufacts.get("playtime_minutes") is not None:
                    universal["playtime_minutes"] = ufacts["playtime_minutes"]
                    universal["playtime_text"] = steam_local_facts.format_playtime(ufacts["playtime_minutes"])
                if ufacts.get("achievements_unlocked") and ufacts.get("achievements_total"):
                    universal["achievements_unlocked"] = ufacts["achievements_unlocked"]
                    universal["achievements_total"] = ufacts["achievements_total"]
                if ufacts.get("last_achievement_name"):
                    universal["last_achievement_name"] = ufacts["last_achievement_name"]
                    if ufacts.get("last_achievement_ts"):
                        universal["last_achievement_ts"] = ufacts["last_achievement_ts"]
                        universal["last_achievement_text"] = steam_local_facts.format_relative_time(
                            ufacts["last_achievement_ts"])
                if ufacts.get("next_achievement_name"):
                    universal["next_achievement_name"] = ufacts["next_achievement_name"]
                    if ufacts.get("next_achievement_progress"):
                        universal["next_achievement_progress"] = ufacts["next_achievement_progress"]
                if ufacts.get("auto_controls"):
                    universal["auto_controls"] = ufacts["auto_controls"]
                if ufacts.get("recording_clips_count"):
                    universal["recording_clips_count"] = ufacts["recording_clips_count"]
                if ufacts.get("last_recording_ts"):
                    universal["last_recording_ts"] = ufacts["last_recording_ts"]
                    universal["last_recording_text"] = steam_local_facts.format_relative_time(
                        ufacts["last_recording_ts"])
                if ufacts.get("last_recording_duration_min"):
                    universal["last_recording_duration_min"] = ufacts["last_recording_duration_min"]
                    universal["last_recording_duration_text"] = steam_local_facts.format_playtime(
                        ufacts["last_recording_duration_min"])
                if ufacts.get("recording_markers_count"):
                    universal["recording_markers_count"] = ufacts["recording_markers_count"]
                if ufacts.get("last_recording_marker"):
                    universal["last_recording_marker"] = ufacts["last_recording_marker"]
                if ufacts.get("has_screenshot"):
                    universal["has_screenshot"] = True
                    if ufacts.get("screenshot_source"):
                        universal["screenshot_source"] = ufacts["screenshot_source"]
                    # The save's own picture shows the very spot; an older one beside it would only confuse.
                    if settings.get("universal_screenshot", True) and not (card.get("media") or {}).get("shot"):
                        try:
                            shot = await asyncio.get_running_loop().run_in_executor(
                                None, lambda: steam_local_facts.read_latest_screenshot_preview(appid, extra_userdata=ud_dirs,
                                    ffmpeg=getattr(self._media(), 'tool', lambda _: None)('ffmpeg') if self._is_standalone() else None))
                            if shot.get("ok"):
                                universal["screenshot_data_url"] = shot["data_url"]
                                universal["screenshot_mtime"] = shot["mtime"]
                                if shot.get("source"):
                                    universal["screenshot_source"] = shot["source"]
                        except Exception:
                            pass
                if universal:
                    card["universal"] = universal
            except Exception:
                pass
        # A slow save/media/screenshot read can outlive a settings toggle.
        current = await self.get_settings()
        if current.get('sfw_mode') is True and await self._sfw_hidden_async(appid, current):
            adult = await self._adult_game_async(appid, current)
            return {"appid": appid, "name": name, "block": None, "facts": [], "media": {},
                    "sfw_hidden": True, "adult_game": bool(adult), "sfw_pending": not adult, "bg_mode": "steam",
                    "standalone": self._is_standalone()}
        if current.get('universal_steam_facts') is False:
            card.pop('universal', None)
        elif current.get('universal_screenshot') is False:
            universal = card.get('universal') or {}
            universal.pop('screenshot_data_url', None)
            universal.pop('screenshot_mtime', None)
            universal.pop('screenshot_source', None)
        result = card_layout.apply_card_layout(ui_i18n.translate_card(card), appid, DATA, current)
        if isinstance(result, dict) and not result.get('sfw_hidden'):
            _ls = result.get("layout_sections") or {}
            _show_ach = _ls.get("achievements", True) is not False
            _show_place = _ls.get("place", True) is not False
            if _show_ach:
                try:
                    import local_trophies
                    _tr_summary = await asyncio.get_running_loop().run_in_executor(
                        None,
                        lambda: local_trophies.get_trophies(
                            DATA,
                            appid,
                            shortcut_info=shortcut_info,
                            display_name=name or (hub or {}).get("name") or "",
                            include_items=False,
                            ra_enabled=current.get("ra_enabled") is True,
                        ),
                    )
                    if isinstance(_tr_summary, dict) and _tr_summary.get("total", 0) > 0:
                        result["trophies_summary"] = _tr_summary
                except Exception:
                    pass
            else:
                result.pop("trophies_summary", None)
            try:
                import session_delta
                _sd_place = ((result.get("block") or {}).get("title") or "") if _show_place else ""
                _sd_univ = result.get("universal") or {}
                _sd_tr = result.get("trophies_summary") or {}
                _sd_ach = (_sd_tr.get("unlocked") if isinstance(_sd_tr.get("unlocked"), int) else _sd_univ.get("achievements_unlocked")) if _show_ach else None
                _sd_obs = float(
                    ((local or {}).get("save") or {}).get("observed_at")
                    or ((hub or {}).get("save") or {}).get("observed_at")
                    or ((result.get("block") or {}).get("observed_at"))
                    or 0
                ) if (local and not local.get("error")) or hub else 0.0
                _sd_save = (local or {}).get("save") or {} if result.get("source") == "deck" else {}
                _recap = await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda: session_delta.observe_and_recap(
                        DATA,
                        appid,
                        place=_sd_place,
                        playtime_min=_sd_univ.get("playtime_minutes"),
                        ach_unlocked=_sd_ach,
                        observed_at=_sd_obs,
                        show_place=_show_place,
                        show_ach=_show_ach,
                        player=self._player(),
                        slot=_sd_save.get("slot") or "",
                        save_seconds=_sd_save.get("play_seconds"),
                    ),
                )
                if _recap:
                    result["session_recap"] = _recap
                else:
                    result.pop("session_recap", None)
            except Exception:
                pass
        if isinstance(result, dict) and not result.get('sfw_hidden') and int(appid) == 2124490:
            if local and not local.get('error'):
                _raw_dos = (local.get('save') or {}).get('progress', {}).get('sh2_dossier')
                if isinstance(_raw_dos, dict):
                    try:
                        _sh2_hidden = 'sh2_ecg' in card_layout.get_game_layout(DATA, appid).get('hidden_facts', [])
                    except Exception:
                        _sh2_hidden = False
                    _hp = _raw_dos.get('health')
                    _avail = list(result.get('available_facts') or [])
                    _avail.append({
                        'id': 'sh2_ecg',
                        'label': ui_i18n.t('sh2_condition_label'),
                        'value': f'{_hp}%' if _hp is not None else '',
                        'hidden': _sh2_hidden,
                        'custom': False,
                    })
                    result['available_facts'] = _avail
                    if not _sh2_hidden:
                        result['sh2_dossier'] = _sh2_strip_icons(_raw_dos)
        # Trophy/session executor work above can also outlive a settings toggle.
        current = await self.get_settings()
        if current.get('sfw_mode') is True and await self._sfw_hidden_async(appid, current):
            adult = await self._adult_game_async(appid, current)
            return {"appid": appid, "name": name, "block": None, "facts": [], "media": {},
                    "sfw_hidden": True, "adult_game": bool(adult), "sfw_pending": not adult, "bg_mode": "steam",
                    "standalone": self._is_standalone()}
        return result

    async def get_card_layout(self, appid):
        aid = card_layout.validate_appid(appid)
        settings = await self.get_settings()
        _sfw_fn = getattr(self, "_sfw_hidden", None)
        if await asyncio.get_running_loop().run_in_executor(None, _sfw_fn, int(aid), settings) if callable(_sfw_fn) else (settings.get("sfw_mode") is True and await self._adult_game_async(int(aid), settings)):
            return card_layout.default_layout()
        return card_layout.get_game_layout(DATA, aid)

    async def set_card_layout(self, appid, layout):
        aid = card_layout.validate_appid(appid)
        settings = await self.get_settings()
        _sfw_fn = getattr(self, "_sfw_hidden", None)
        if await asyncio.get_running_loop().run_in_executor(None, _sfw_fn, int(aid), settings) if callable(_sfw_fn) else (settings.get("sfw_mode") is True and await self._adult_game_async(int(aid), settings)):
            return card_layout.default_layout()
        return card_layout.set_game_layout(DATA, aid, layout)

    async def reset_card_layout(self, appid):
        aid = card_layout.validate_appid(appid)
        settings = await self.get_settings()
        _sfw_fn = getattr(self, "_sfw_hidden", None)
        if await asyncio.get_running_loop().run_in_executor(None, _sfw_fn, int(aid), settings) if callable(_sfw_fn) else (settings.get("sfw_mode") is True and await self._adult_game_async(int(aid), settings)):
            return card_layout.default_layout()
        return card_layout.reset_game_layout(DATA, aid)

    async def export_profile(self):
        try:
            return profile_sync.export_profile(DATA)
        except (ValueError, OSError):
            return {"ok": False, "error": "export_failed"}

    async def import_profile(self, payload, mode="merge", dry_run=False):
        try:
            return profile_sync.import_profile(DATA, payload, mode=mode, dry_run=bool(dry_run))
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "import_failed"}

    async def export_profile_file(self):
        """Export portable notes + card layouts JSON to Desktop/Downloads without leaking paths."""
        try:
            return await asyncio.get_running_loop().run_in_executor(
                None, profile_sync.export_profile_to_downloads, DATA)
        except (ValueError, FileExistsError, OSError):
            return {"ok": False, "error": "export_failed"}

    async def import_latest_profile(self, mode="merge", dry_run=True, expected_sha256=None):
        """Preview (dry_run=True) or apply latest continue-profile*.json from Desktop/Downloads."""
        try:
            return await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: profile_sync.import_latest_profile_from_downloads(
                    DATA,
                    mode=mode,
                    dry_run=bool(dry_run),
                    expected_sha256=expected_sha256 if isinstance(expected_sha256, str) and expected_sha256 else None,
                ),
            )
        except (ValueError, FileNotFoundError, OSError):
            return {"ok": False, "error": "import_failed"}

    def _get_lan_sync(self):
        mgr = getattr(self, "_lan_sync", None)
        if mgr is None:
            mgr = lan_sync.LanSyncManager()
            self._lan_sync = mgr
        return mgr

    async def lan_share_start(self, ttl_seconds=180):
        """Start an opt-in temporary PIN-authenticated local Wi-Fi profile share."""
        try:
            if (
                isinstance(ttl_seconds, (int, float))
                and not isinstance(ttl_seconds, bool)
                and math.isfinite(ttl_seconds)
            ):
                ttl = int(ttl_seconds)
            else:
                ttl = 180
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: self._get_lan_sync().start(DATA, ttl_seconds=ttl)
            )
        except (ValueError, TypeError, OverflowError, OSError):
            return {"ok": False, "active": False, "error": "share_failed"}

    async def lan_share_status(self):
        return self._get_lan_sync().status()

    async def lan_share_stop(self):
        return self._get_lan_sync().stop()

    async def lan_share_discover(self, timeout=1.2):
        """Discover active Continue? Wi-Fi LAN share peers via local UDP probe."""
        try:
            t_sec = float(timeout) if isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and math.isfinite(timeout) else 1.2
            peers = await asyncio.get_running_loop().run_in_executor(
                None, lambda: lan_sync.discover_lan_peers(timeout=t_sec)
            )
            return {"ok": True, "peers": peers}
        except (ValueError, TypeError, OverflowError, OSError):
            return {"ok": False, "peers": [], "error": "discover_failed"}

    async def lan_receive_profile(self, address, pin, mode="merge", dry_run=True, expected_sha256=None):
        """Preview (dry_run=True) or apply a portable profile from a PIN-authenticated local LAN peer."""
        try:
            sha = expected_sha256 if isinstance(expected_sha256, str) and expected_sha256 else None
            return await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: lan_sync.receive_profile_from_lan(
                    DATA,
                    address,
                    pin,
                    mode=mode if isinstance(mode, str) else "merge",
                    dry_run=bool(dry_run),
                    expected_sha256=sha,
                ),
            )
        except (ValueError, TypeError, OverflowError, OSError):
            return {"ok": False, "error": "import_failed"}

    async def import_scene_pack(self, appid):
        """Install the newest continue-scene-*.zip for this game from Desktop/Downloads."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        if await self._sfw_hidden_async(aid, await self.get_settings()):
            return {"ok": False, "error": "sfw_hidden"}
        try:
            return await asyncio.get_running_loop().run_in_executor(None, scene_packs.import_from_downloads, DATA, aid)
        except Exception as error:
            decky.logger.warning("scene pack import failed: %s", type(error).__name__)
            return {"ok": False, "error": "damaged"}

    async def remove_scene_pack(self, appid, pack):
        """Delete an installed scene pack and return its game to the automatic background."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        result = await asyncio.get_running_loop().run_in_executor(None, scene_packs.remove, DATA, aid, pack)
        if result["ok"]:
            mode = ((await self.get_settings()).get("game_bg") or {}).get(str(aid), "")
            if mode == "scene:" + pack or mode.startswith("scene:" + pack + "/"):
                await self.set_game_bg(aid, "auto")
        return result

    async def import_community_reader(self, appid, spec=None):
        """Install a validated Community JSON Reader from payload or Downloads/<appid>.json."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        try:
            import community_readers
            if spec is not None:
                if not isinstance(spec, dict):
                    return {"ok": False, "error": "invalid_spec"}
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: community_readers.import_reader_spec(DATA, aid, spec)
                )
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: community_readers.import_reader_from_downloads(DATA, aid)
            )
        except Exception:
            return {"ok": False, "error": "invalid_spec"}

    # ───── games added by the community: one shared list on GitHub, off by default ─────
    def _refresh_catalog(self):
        """One download at a time; whoever asks meanwhile waits for the same one."""
        import community_catalog
        turn = community_catalog.turn()
        asked, job = getattr(self, "_catalog_job", (None, None))
        if job is None or job.done() or asked != turn:
            job = asyncio.get_running_loop().run_in_executor(None, community_catalog.refresh, DATA, turn)
            job.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            self._catalog_job = (turn, job)
        return job

    async def get_community_catalog(self, appid=None):
        """State of the shared list, and who added this game if a community definition is what reads it."""
        import community_catalog
        import community_readers
        aid = _appid(appid) if appid else None
        settings = await self.get_settings()
        aid = getattr(self, "_catalog_copies", {}).get(aid, aid)

        def look():
            reader = None if aid is None or aid in deck_saves.READERS else community_readers.about(aid, DATA)
            return {**community_catalog.status(DATA), "reader": reader}
        state = await asyncio.get_running_loop().run_in_executor(None, look)
        return {"enabled": settings.get("community_catalog") is True, **state}

    async def refresh_community_catalog(self):
        """Look for a newer list now. Works only while the switch is on."""
        late = False
        if (await self.get_settings()).get("community_catalog") is True:
            try:
                await asyncio.wait_for(asyncio.shield(self._refresh_catalog()), 50)
            except asyncio.TimeoutError:
                late = True   # it may still finish; the next look at the state will show it
        state = await self.get_community_catalog()
        return {**state, "error": "network"} if late else state

    async def get_trophies(self, appid, name=""):
        """Return full local/emulator trophy list (RPCS3, shadPS4, local pack, opt-in RA)."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        try:
            settings = await self.get_settings()
            if await self._sfw_hidden_async(aid, settings):
                return {"ok": False, "error": "sfw_hidden"}
            import local_trophies
            import non_steam_resolver
            nm = name if isinstance(name, str) else ""
            info = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: non_steam_resolver.resolve_shortcut(
                    aid,
                    name=nm,
                    data_dir=DATA,
                    known_reader_appids=set(deck_saves.READERS),
                    userdata_dirs=self._shortcut_userdata_dirs(),
                ),
            )
            data = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: local_trophies.get_trophies(
                    DATA,
                    aid,
                    shortcut_info=info,
                    display_name=nm or info.get("display_name") or "",
                    include_items=True,
                    ra_enabled=settings.get("ra_enabled") is True,
                ),
            )
            if not data:
                return {"ok": False, "error": "not_found"}
            return {"ok": True, **data}
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "read_failed"}

    async def poll_trophy_toasts(self, game_running=None):
        """Return and drain any pending live trophy unlock toast events."""
        tw = getattr(self, "_trophy_watcher", None)
        if tw is None:
            return []
        try:
            if isinstance(game_running, bool):
                self._trophy_game_running = game_running
                tw.set_game_running(game_running)
            settings = await self.get_settings()
            raw = tw.pop_toasts()
            if settings.get("sfw_mode") is not True:
                return raw
            about_snapshot = await self._about_cache_async()
            out = []
            for ev in raw:
                if not isinstance(ev, dict):
                    continue
                if ev.get("source") == "test":
                    out.append(ev)
                    continue
                if getattr(self, "_sfw_unverified_fail_closed", False):
                    continue
                cand_aids = []
                aid = _appid(ev.get("appid"))
                if aid is not None:
                    cand_aids.append(aid)
                for extra in (ev.get("matched_appids") or ()):
                    eaid = _appid(extra)
                    if eaid is not None and eaid not in cand_aids:
                        cand_aids.append(eaid)
                if any(self._adult_game(x, settings, about_snapshot) for x in cand_aids):
                    continue
                check_ev = getattr(tw, "_is_event_sfw_hidden", None)
                if callable(check_ev) and check_ev(ev):
                    continue
                out.append(ev)
            return out
        except Exception:
            return []

    async def test_trophy_toast(self):
        """Emit a localized test trophy toast (and sound/overlay according to settings)."""
        try:
            import trophy_watcher
            s = await self.get_settings()
            toast_on = s.get("trophy_toast_enabled", True) is not False
            sound_on = s.get("trophy_sound_enabled") is True
            if not toast_on:
                return {"ok": True, "toast": None, "disabled": True}
            tw = getattr(self, "_trophy_watcher", None)
            if tw is None:
                tw = trophy_watcher.TrophyWatcher(
                    DATA,
                    sound_enabled=sound_on,
                    toast_enabled=True,
                )
                self._trophy_watcher = tw
            ev = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: tw.emit_test_toast(
                    force_sound=sound_on,
                    force_win=True,
                    enqueue=False,
                ),
            )
            return {"ok": True, "toast": ev}
        except Exception:
            return {"ok": False, "error": "toast_failed"}

    async def set_ra_credentials(self, username="", api_key=""):
        """Store or clear opt-in RetroAchievements credentials locally (never exported)."""
        if not isinstance(username, str) or not isinstance(api_key, str):
            return {"ok": False, "error": "invalid_credentials"}
        try:
            import local_trophies
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: local_trophies.save_ra_credentials(DATA, username, api_key)
            )
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "invalid_credentials"}

    async def get_non_steam_link(self, appid, name=""):
        """Return resolved Non-Steam / emulator metadata and any user-configured link."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        settings = await self.get_settings()
        if await self._sfw_hidden_async(aid, settings):
            return {"ok": True, "appid": aid, "resolved": None, "link": {}, "sfw_suppressed": True}
        try:
            import non_steam_resolver
            nm = name if isinstance(name, str) else ""
            resolved = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: non_steam_resolver.resolve_shortcut(
                    aid,
                    name=nm,
                    data_dir=DATA,
                    known_reader_appids=set(deck_saves.READERS),
                    userdata_dirs=self._shortcut_userdata_dirs(),
                ),
            )
            link = non_steam_resolver.load_user_links(DATA).get(str(aid), {})
            return {"ok": True, "appid": aid, "resolved": resolved, "link": link, "built_in": aid in deck_saves.READERS}
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "resolve_failed"}

    async def set_non_steam_link(self, appid, link=None):
        """Save or clear a user-configured Non-Steam reader / emulator / TitleID link."""
        aid = _appid(appid)
        if aid is None:
            return {"ok": False, "error": "invalid_appid"}
        settings = await self.get_settings()
        if await self._sfw_hidden_async(aid, settings):
            return {"ok": False, "error": "sfw_hidden"}
        if link is not None and not isinstance(link, dict):
            return {"ok": False, "error": "invalid_link"}
        try:
            import non_steam_resolver
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: non_steam_resolver.set_user_link(DATA, aid, link)
            )
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "save_failed"}

    async def get_custom_emu_roots(self):
        """Return count and folder basenames of user-configured custom emulator save roots (no full paths)."""
        try:
            import emulator_saves
            roots = await asyncio.get_running_loop().run_in_executor(
                None, lambda: emulator_saves.load_custom_emu_roots(DATA)
            )
            return {"ok": True, "count": len(roots), "names": [emulator_saves.safe_root_label(p) for p in roots]}
        except (ValueError, TypeError, OSError):
            return {"ok": False, "error": "read_failed"}

    async def set_custom_emu_roots(self, roots=None, append=False):
        """Validate and atomically store custom emulator save root directories."""
        if roots is None:
            roots = []
        if not isinstance(roots, list):
            return {"ok": False, "error": "invalid_roots"}
        try:
            import emulator_saves
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: emulator_saves.save_custom_emu_roots(DATA, roots, append=bool(append))
            )
        except ValueError as exc:
            err = "limit_reached" if "limit" in str(exc).lower() else "save_failed"
            return {"ok": False, "error": err}
        except (TypeError, OSError):
            return {"ok": False, "error": "save_failed"}

    async def get_resume_note(self, appid):
        appid = _appid(appid)
        if appid is None:
            return None
        try:
            settings = await self.get_settings()
            if await self._sfw_hidden_async(appid, settings):
                return None
            notes = getattr(self, "_resume_notes", None) or ResumeNotes(os.path.join(DATA, "resume_notes.json"))
            return notes.get(str(appid))
        except Exception:
            return None

    async def get_resume_entry(self, appid):
        appid = _appid(appid)
        if appid is None:
            return {"note": "", "controls": "", "updated_at": None}
        try:
            settings = await self.get_settings()
            if await self._sfw_hidden_async(appid, settings):
                return {"note": "", "controls": "", "updated_at": None}
            notes = getattr(self, "_resume_notes", None) or ResumeNotes(os.path.join(DATA, "resume_notes.json"))
            return notes.get_entry(str(appid))
        except Exception:
            return {"note": "", "controls": "", "updated_at": None}

    async def set_resume_note(self, appid, note="", controls=None):
        if not isinstance(note, str) or (controls is not None and not isinstance(controls, str)):
            return {"error": "invalid_input"}
        appid = _appid(appid)
        if appid is None:
            return {"error": "invalid_appid"} if controls is not None else None
        try:
            settings = await self.get_settings()
            if await self._sfw_hidden_async(appid, settings):
                return {"error": "sfw_hidden"} if controls is not None else None
        except Exception as e:
            decky.logger.warning("resume_notes sfw check %s: %s", appid, e)
            return {"error": "write_failed"} if controls is not None else None
        if controls is not None:
            try:
                notes = getattr(self, "_resume_notes", None) or ResumeNotes(os.path.join(DATA, "resume_notes.json"))
                stored = notes.set_entry(str(appid), note, controls)
                return stored if isinstance(stored, dict) else {"note": "", "controls": "", "updated_at": None}
            except Exception as e:
                decky.logger.warning("resume_notes set_entry %s: %s", appid, e)
                return {"error": "write_failed"}
        try:
            notes = getattr(self, "_resume_notes", None) or ResumeNotes(os.path.join(DATA, "resume_notes.json"))
            return notes.set(str(appid), note)
        except Exception as e:
            decky.logger.warning("resume_notes set %s: %s", appid, e)
            return None

    async def get_universal_facts(self, appid):
        appid = _appid(appid)
        if appid is None:
            return {}
        settings = await self.get_settings()
        if await self._sfw_hidden_async(appid, settings) or settings.get('universal_steam_facts') is False:
            return {}
        try:
            ud_dirs = self._shortcut_userdata_dirs()
            facts = await asyncio.get_running_loop().run_in_executor(
                None, lambda: steam_local_facts.get_facts(appid, extra_userdata=ud_dirs))
            result = {}
            if facts.get("last_played_ts"):
                result["last_played_ts"] = facts["last_played_ts"]
                result["last_played_text"] = steam_local_facts.format_relative_time(facts["last_played_ts"])
            if facts.get("playtime_minutes") is not None:
                result["playtime_minutes"] = facts["playtime_minutes"]
                result["playtime_text"] = steam_local_facts.format_playtime(facts["playtime_minutes"])
            if facts.get("achievements_unlocked") and facts.get("achievements_total"):
                result["achievements_unlocked"] = facts["achievements_unlocked"]
                result["achievements_total"] = facts["achievements_total"]
            if facts.get("last_achievement_name"):
                result["last_achievement_name"] = facts["last_achievement_name"]
                if facts.get("last_achievement_ts"):
                    result["last_achievement_ts"] = facts["last_achievement_ts"]
                    result["last_achievement_text"] = steam_local_facts.format_relative_time(
                        facts["last_achievement_ts"])
            if facts.get("recording_clips_count"):
                result["recording_clips_count"] = facts["recording_clips_count"]
            if facts.get("last_recording_ts"):
                result["last_recording_ts"] = facts["last_recording_ts"]
                result["last_recording_text"] = steam_local_facts.format_relative_time(
                    facts["last_recording_ts"])
            if facts.get("last_recording_duration_min"):
                result["last_recording_duration_min"] = facts["last_recording_duration_min"]
                result["last_recording_duration_text"] = steam_local_facts.format_playtime(
                    facts["last_recording_duration_min"])
            if facts.get("recording_markers_count"):
                result["recording_markers_count"] = facts["recording_markers_count"]
            if facts.get("last_recording_marker"):
                result["last_recording_marker"] = facts["last_recording_marker"]
            if facts.get("has_screenshot"):
                result["has_screenshot"] = True
                if facts.get("screenshot_source"):
                    result["screenshot_source"] = facts["screenshot_source"]
            settings = await self.get_settings()
            if await self._sfw_hidden_async(appid, settings) or settings.get('universal_steam_facts') is False:
                return {}
            return result
        except Exception as e:
            decky.logger.warning("universal_facts %s: %s", appid, e)
            return {}

    async def get_universal_screenshot(self, appid):
        appid = _appid(appid)
        if appid is None:
            return {"ok": False, "error": "invalid_appid"}
        settings = await self.get_settings()
        if await self._sfw_hidden_async(appid, settings):
            return {"ok": False, "error": "sfw_mode"}
        if not settings.get("universal_screenshot", True):
            return {"ok": False, "error": "disabled"}
        try:
            ud_dirs = self._shortcut_userdata_dirs()
            result = await asyncio.get_running_loop().run_in_executor(
                None, lambda: steam_local_facts.read_latest_screenshot_preview(appid, extra_userdata=ud_dirs,
                    ffmpeg=getattr(self._media(), 'tool', lambda _: None)('ffmpeg') if self._is_standalone() else None))
            settings = await self.get_settings()
            if await self._sfw_hidden_async(appid, settings):
                return {"ok": False, "error": "sfw_mode"}
            if settings.get('universal_screenshot') is False:
                return {"ok": False, "error": "disabled"}
            return result
        except Exception as e:
            decky.logger.warning("screenshot %s: %s", appid, e)
            return {"ok": False, "error": "read_error"}

    async def get_media_status(self):
        """Capabilities and cache counters; always JSON-serializable."""
        if not self._is_standalone():
            return {"standalone": False}
        media = await asyncio.get_running_loop().run_in_executor(None, self._media().status)
        return {"standalone": True, **media}

    async def install_ytdlp(self, consent=False, force=False, purpose="youtube"):
        if not self._is_standalone():
            return {"ok": False, "standalone": False}
        if consent is not True:
            return {"ok": False, "consent_required": True}
        if type(force) is not bool or purpose not in ("youtube", "theme"):
            return {"ok": False, "error": "Invalid install options"}
        if not (await self.get_power()).get("ac"):
            return {"ok": False, "deferred": "battery"}
        lock = self._media_lock()
        if lock.locked():
            return {"ok": False, "deferred": "busy"}
        if not await asyncio.get_running_loop().run_in_executor(None, self._media_work_allowed):
            return {"ok": False, "deferred": "power_or_game"}
        with _settings_io_lock:
            settings = self._get_settings()
            read_err = getattr(self, "_settings_read_err", None)
            if read_err is not None:
                return {"ok": False, "error": type(read_err).__name__}
            settings["theme_music_consent" if purpose == "theme" else "youtube_consent"] = True
            try:
                self._write_settings(settings)
            except OSError as e:
                return {"ok": False, "error": type(e).__name__}
        try:
            async with lock:
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: self._media().install_ytdlp(True, bool(force)))
        except Exception as e:
            decky.logger.warning("yt-dlp install: %s", type(e).__name__)
            return {"ok": False, "error": type(e).__name__ if isinstance(e, OSError) else f"{type(e).__name__}: {e}"[:240]}

    async def refresh_media(self, appid, name="", game_running=False, source=None, force=False):
        """Latest requested game wins; older waiters never start expensive work."""
        if not self._is_standalone():
            return {"ok": False, "standalone": False}
        appid = _appid(appid)
        if appid is None or source is not None and source not in BG_SOURCES:
            return {"ok": False, "error": "Invalid media request"}
        settings = await self.get_settings()
        if await self._sfw_hidden_verified(appid, settings):
            return {"ok": False, "disabled": True, "reason": "sfw_mode"}
        seq = getattr(self, "_media_refresh_seq", 0) + 1
        self._media_refresh_seq = seq
        self._media_game_running = bool(game_running)
        power = await self.get_power()
        if game_running:
            return {"ok": False, "deferred": "game_running"}
        if not power.get("ac"):
            return {"ok": False, "deferred": "battery"}
        settings = await self.get_settings()
        selected = source or (settings.get("game_source") or {}).get(str(appid)) or settings.get("bg_source") or "steam"
        if selected == "youtube" and not settings.get("youtube_consent"):
            return {"ok": False, "consent_required": True, "source": "youtube"}
        if selected == "recording" and not settings.get("recording_enabled"):
            return {"ok": False, "disabled": True, "source": "recording"}
        lock = self._media_lock()
        async with lock:
            if seq != self._media_refresh_seq:
                return {"ok": False, "deferred": "superseded"}
            settings = await self.get_settings()
            if await self._sfw_hidden_verified(appid, settings):
                return {"ok": False, "disabled": True, "reason": "sfw_mode"}
            if not await asyncio.get_running_loop().run_in_executor(None, self._media_work_allowed):
                return {"ok": False, "deferred": "power_or_game"}
            self._media_active_seq = seq
            try:
                return await asyncio.get_running_loop().run_in_executor(
                    None, lambda: self._media().build(appid, name, settings, selected, force=bool(force)))
            except Exception as exc:
                if seq != self._media_refresh_seq:
                    return {"ok": False, "deferred": "superseded"}
                return {"ok": False, "error": type(exc).__name__ if isinstance(exc, OSError) else f"{type(exc).__name__}: {exc}"[:240]}
            finally:
                self._media_active_seq = None

    def _media_lock(self):
        if getattr(self, "_standalone_lock", None) is None:
            self._standalone_lock = asyncio.Semaphore(1)
        return self._standalone_lock

    async def set_media_context(self, game_running=False):
        """Heartbeat from Steam UI; the worker also checks /proc and AC itself."""
        if not self._is_standalone():
            return {"standalone": False}
        self._media_game_running = bool(game_running)
        return {"standalone": True, "game_running": self._media_game_running}

    @staticmethod
    def _running_game():
        # Steam supplies SteamAppId to the game and its runtime processes.
        # Read only the required marker; never log process environments.
        for path in glob.glob("/proc/[0-9]*/environ"):
            try:
                with open(path, "rb") as stream:
                    values = stream.read(65536).split(b"\0")
                for value in values:
                    if value.startswith(b"SteamAppId="):
                        appid = int(value.split(b"=", 1)[1] or 0)
                        if appid > 0 and appid != 1812620:
                            return True
            except (OSError, ValueError):
                pass
        return False

    def _media_work_allowed(self):
        active = getattr(self, "_media_active_seq", None)
        return (self._is_standalone() and (active is None or active == getattr(self, "_media_refresh_seq", active))
                and not getattr(self, "_media_game_running", False)
                and self._power_sync().get("ac") and not self._running_game())

    async def clear_media_cache(self):
        if not self._is_standalone():
            return {"ok": False, "standalone": False}
        lock = self._media_lock()
        if lock.locked():
            return {"ok": False, "deferred": "busy"}
        async with lock:
            try:
                return await asyncio.get_running_loop().run_in_executor(None, self._media().clear)
            except Exception as exc:
                return {"ok": False, "error": type(exc).__name__ if isinstance(exc, OSError) else f"{type(exc).__name__}: {exc}"[:240]}

    async def collect_save_request_bundle(self, appid):
        """Explicit local export only; does not upload or modify save directories."""
        aid = _appid(appid)
        if aid is not None:
            settings = await self.get_settings()
            if await self._sfw_hidden_verified(aid, settings):
                return {"ok": False, "error": "sfw_hidden"}
        import save_request_bundle
        try:
            sr = self._steam_root()
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: save_request_bundle.collect_bundle(appid, steam_root=sr))
        except ValueError as error:
            return {"ok": False, "error": str(error)}
        except OSError:
            return {"ok": False, "error": "Cannot read saves or write bundle; check Desktop/Downloads and existing ZIPs"}

    async def preview_tester_report(self):
        if not self._is_standalone():
            return {"ok": False, "standalone": False}
        import tester_report
        import secrets
        try:
            settings = await self.get_settings()
            report = await asyncio.get_running_loop().run_in_executor(
                None, tester_report.collect, self, settings, decky, DATA)
            payload = tester_report.encode(report)
            token = secrets.token_hex(16)
            self._tester_preview = (token, time.monotonic(), payload)
            return {"ok": True, "token": token, "preview": payload,
                    "bytes": len(payload.encode("utf-8"))}
        except Exception as error:
            return {"ok": False, "error": tester_report.sanitize(
                f"{type(error).__name__}: {error}", tester_report.privacy_names(self._steam_root()))}

    async def save_tester_report(self, token):
        if not self._is_standalone():
            return {"ok": False, "standalone": False}
        import tester_report
        preview = getattr(self, "_tester_preview", None)
        if not preview or token != preview[0] or time.monotonic() - preview[1] > 900:
            return {"ok": False, "error": "Preview expired; collect and review again"}
        self._tester_preview = None  # Consume before the executor yields.
        try:
            path = await asyncio.get_running_loop().run_in_executor(None, tester_report.save, preview[2])
            return {"ok": True, "filename": path.name, "folder": path.parent.name}
        except Exception as error:
            return {"ok": False, "error": tester_report.sanitize(
                f"{type(error).__name__}: {error}", tester_report.privacy_names(self._steam_root()))}

    async def get_hltb(self, appid, name=""):
        aid = _appid(appid)
        if aid is None:
            return None
        try:
            settings = await self.get_settings()
            if await self._sfw_hidden_verified(aid, settings):
                return None
            hltb = getattr(self, "hltb", None)
            if hltb is None:
                self.hltb = HLTB(DATA)
                hltb = self.hltb
            return await hltb.get(aid, name)
        except Exception as e:
            decky.logger.warning("HLTB %s: %s", appid, e)
            return None

    # ───── updates: GitHub Releases once a day; Decky itself installs them (dialog + check of the SHA-256) ─────
    REPO = "Alexsander720/continue"

    @staticmethod
    def _version_tuple(v):
        if not isinstance(v, str) or not re.fullmatch(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", v):
            return None
        return tuple(int(x) for x in v.removeprefix("v").split("."))

    def _current_version(self):
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "package.json"), encoding="utf-8") as f:
                return json.load(f).get("version") or "0"
        except (OSError, ValueError):
            return "0"

    def _fetch_release(self):
        req = urllib.request.Request(f"https://api.github.com/repos/{self.REPO}/releases/latest",
                                     headers={"User-Agent": "Continue-Deck", "Accept": "application/vnd.github+json"})
        rel = json.loads(self._release_bytes(req, 1024 * 1024).decode("utf-8"))
        tag = rel.get("tag_name")
        if rel.get("draft") or rel.get("prerelease") or self._version_tuple(tag) is None:
            raise ValueError("Release must have a stable semantic version tag")
        version = tag.removeprefix("v")
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets") or []}
        zip_name = f"continue-deck-{version}.zip"
        url, checksum_url = assets.get(zip_name), assets.get(zip_name + ".sha256")
        if not self._release_asset_url(url) or not self._release_asset_url(checksum_url):
            raise ValueError("Release assets must be official Continue HTTPS downloads")
        if (urllib.parse.unquote(urllib.parse.urlsplit(url).path).rsplit("/", 1)[-1] != zip_name
                or urllib.parse.unquote(urllib.parse.urlsplit(checksum_url).path).rsplit("/", 1)[-1] != zip_name + ".sha256"):
            raise ValueError("Release asset URL and version disagree")
        raw = self._release_bytes(urllib.request.Request(checksum_url, headers={"User-Agent": "Continue-Deck"}), 4096).decode("ascii")
        m = re.fullmatch(r"([0-9a-fA-F]{64})(?:[ \t]+\*?([^\r\n]+))?\r?\n?", raw)
        if not m or (m[2] is not None and m[2] != zip_name):
            raise ValueError("Release checksum is missing or invalid")
        sha = m[1].lower()
        page = rel.get("html_url")
        if not isinstance(page, str) or not page.startswith(f"https://github.com/{self.REPO}/releases/"):
            page = f"https://github.com/{self.REPO}/releases"
        return {"version": version, "url": url, "sha256": sha,
                "notes": (rel.get("body") or "")[:1500], "page": page}

    @classmethod
    def _release_asset_url(cls, value):
        if not isinstance(value, str):
            return False
        try:
            u = urllib.parse.urlsplit(value)
            prefix = f"/{cls.REPO}/releases/download/"
            parts = urllib.parse.unquote(u.path).split("/")
            return (u.scheme == "https" and u.netloc == "github.com" and not u.query and not u.fragment
                    and u.path.startswith(prefix) and len(u.path[len(prefix):].split("/")) == 2
                    and all(p and p not in (".", "..") and "\\" not in p for p in parts[1:]))
        except ValueError:
            return False

    def _release_bytes(self, request, limit):
        response = urllib.request.urlopen(request, timeout=10, context=self._ssl())
        try:
            # GitHub redirects downloads to its official signed asset CDN.
            final = response.geturl() if hasattr(response, "geturl") else request.full_url
            parsed = urllib.parse.urlsplit(final)
            if parsed.scheme != "https" or parsed.netloc not in ("api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"):
                raise ValueError("Untrusted release redirect")
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Release response exceeds size limit")
            return raw
        finally:
            response.close()

    async def check_update(self, force=False):
        """{"current", "latest", "available", "url", "sha256", "notes"}; asks once a day (kept in update.json).
        Only in a packed release (build_deck_zip.py adds RELEASE.json): a public ZIP over a working copy would remove
        what the copy has on top, so there are no updates there."""
        if not self._is_standalone():
            return {"current": "dev", "available": False, "dev": True}
        path = os.path.join(DATA, "update.json")
        try:
            with open(path, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            c = {}
        failed = bool(c.get("error"))
        if force or (time.time() >= c.get("retry_after", 0) and (failed or time.time() - c.get("at", 0) > 86400)):
            try:
                rel = await asyncio.get_running_loop().run_in_executor(None, self._fetch_release)
                if not rel.get("none") and (not re.fullmatch(r"[0-9a-f]{64}", rel.get("sha256") or "") or not self._release_asset_url(rel.get("url"))):
                    raise ValueError("Incomplete release metadata")
                c = {"at": time.time(), "rel": rel}
                _atomic_json(path, c)
            except Exception as e:
                decky.logger.info("update check: %s", e)
                c = {"at": c.get("at", 0), "rel": c.get("rel") or {}, "error": True, "retry_after": time.time() + 900}
                try:
                    _atomic_json(path, c)
                except OSError:
                    pass
        cur, rel = self._current_version(), c.get("rel") or {}
        current_version, latest_version = self._version_tuple(cur), self._version_tuple(rel.get("version"))
        avail = bool(not c.get("error") and rel.get("version") and re.fullmatch(r"[0-9a-f]{64}", rel.get("sha256") or "")
                     and self._release_asset_url(rel.get("url"))
                     and urllib.parse.unquote(urllib.parse.urlsplit(rel["url"]).path).rsplit("/", 1)[-1]
                         == f"continue-deck-{rel['version']}.zip"
                     and current_version is not None and latest_version is not None and latest_version > current_version)
        return {"current": cur, "latest": rel.get("version"), "available": avail, "url": rel.get("url"),
                "sha256": rel.get("sha256"), "notes": rel.get("notes"), "page": rel.get("page"), "checked_at": c.get("at"),
                "error": bool(c.get("error")), "retry_after": max(0, min(900, c.get("retry_after", 0) - time.time()))}

    # ───── power: live background only on AC ─────
    async def get_power(self):
        return self._power_sync()

    @staticmethod
    def _power_sync():
        ac = None
        for p in glob.glob("/sys/class/power_supply/*"):
            try:
                with open(f"{p}/type") as stream:
                    kind = stream.read().strip()
                if kind in ("Mains", "USB", "USB_C", "USB_PD") and os.path.exists(f"{p}/online"):
                    with open(f"{p}/online") as stream:
                        ac = (ac or False) or stream.read().strip() == "1"
            except OSError:
                pass
        bat = next(iter(glob.glob("/sys/class/power_supply/BAT*")), None)
        pct = None
        if bat:
            try:
                with open(f"{bat}/capacity") as stream:
                    pct = int(stream.read())
                if ac is None:
                    with open(f"{bat}/status") as stream:
                        ac = stream.read().strip() in ("Charging", "Full", "Not charging")
            except (OSError, ValueError):
                pass
        return {"ac": bool(ac), "battery": pct}

# Public standalone adapter; owner source and default behavior are unchanged.
if os.name != "nt":
    from deck_music_backend import with_music
    Plugin = with_music(Plugin, DATA)
