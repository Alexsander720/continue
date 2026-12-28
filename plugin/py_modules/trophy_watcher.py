"""Live local trophy unlock watcher, diff engine, toast queue & Steam sound player.

Monitors local trophy unlock sources during gameplay (stdlib-only, zero bundled
copyrighted audio):
  1. Declarative Trophy Packs: DATA/trophies/<appid>.log + <appid>.json
  2. RPCS3 (PS3): TROPUSR.DAT + localized TROP_XX.SFM / TROPCONF.SFM + TROP*.PNG
  3. shadPS4 (PS4): Xml/TROP.XML + Icons/TROP*.PNG

On each newly unlocked trophy:
  - Enqueues a sanitized toast payload (id, game_title, name, desc, grade,
    source, optional verified icon_data_url, unlocked_at) into a bounded FIFO
    queue polled by Steam Deck Game Mode / PC Big Picture UI (`poll_trophy_toasts`).
  - Plays Steam's own local `deck_ui_achievement_toast.wav` (or optional user
    `DATA/trophy_sound.wav`) when `sound_enabled` is True.
  - On Windows PC, displays a click-through topmost non-focus-stealing Win32
    overlay toast (`pc/trophy_toast_win.py`) when `toast_enabled` is True.

Never raises, never exposes filesystem paths/usernames/SteamIDs, stops cleanly.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path
from typing import Any, Callable, Optional

from ddsaves._engines import bounded_read_bytes
import local_trophies as lt
from non_steam_resolver import _is_unsafe_path

_MAX_PENDING_TOASTS = 32
_TOAST_TTL_SEC = 60.0
_MAX_WATCHED_DIRS = 128
_MAX_INACTIVE_PATHS = 64

_HEADER_I18N = {
    "en": "Trophy Unlocked",
    "ru": "Трофей получен",
    "uk": "Трофей отримано",
    "de": "Trophäe freigeschaltet",
    "es": "Trofeo desbloqueado",
    "pt-br": "Troféu conquistado",
    "zh-cn": "奖杯已解锁",
}
_TEST_TOAST_I18N = {
    "en": ("First Steps", "In-game trophy alerts are ready."),
    "ru": ("Первые шаги", "Уведомления о трофеях во время игры работают."),
    "uk": ("Перші кроки", "Сповіщення про трофеї під час гри працюють."),
    "de": ("Erste Schritte", "Trophäen-Benachrichtigungen im Spiel sind bereit."),
    "es": ("Primeros pasos", "Las alertas de trofeos en juego están listas."),
    "pt-br": ("Primeiros passos", "Alertas de troféus no jogo estão prontos."),
    "zh-cn": ("初出茅庐", "游戏内奖杯提示已就绪。"),
}


def _active_lang(language: Optional[str] = None) -> str:
    code = (language or os.environ.get("CONTINUE_LANG") or "en").strip().lower().replace("_", "-")
    if code in _HEADER_I18N:
        return code
    base = code.split("-", 1)[0]
    return base if base in _HEADER_I18N else "en"


def find_steam_toast_sound(data_dir: Optional[Path | str] = None) -> Optional[Path]:
    """Locate user custom DATA/trophy_sound.wav or Steam's own achievement toast wav."""
    candidates: list[Path] = []
    if data_dir is not None:
        candidates.append(Path(data_dir) / "trophy_sound.wav")
    if sys.platform == "win32":
        for var in ("ProgramFiles(x86)", "ProgramFiles"):
            base = os.environ.get(var, "")
            if base:
                candidates.append(Path(base) / "Steam" / "steamui" / "sounds" / "deck_ui_achievement_toast.wav")
    else:
        try:
            from ddsaves._common import deck_home
            home = deck_home()
        except Exception:
            home = Path.home()
        candidates.extend([
            home / ".local" / "share" / "Steam" / "steamui" / "sounds" / "deck_ui_achievement_toast.wav",
            home / ".steam" / "steam" / "steamui" / "sounds" / "deck_ui_achievement_toast.wav",
        ])
    for p in candidates:
        if not _is_unsafe_path(p) and p.is_file():
            return p
    return None


class _AudioPlayers:
    """Own at most four players; wait for every child, including during shutdown."""

    def __init__(self):
        self._lock = threading.Lock()
        self._players = []
        self._reaper = None
        self.closed = False

    def _reap_locked(self):
        for proc in self._players[:]:
            if proc.poll() is not None:
                proc.wait()
                self._players.remove(proc)

    def play(self, command):
        with self._lock:
            self._reap_locked()
            if self.closed or len(self._players) >= 4:
                return False
            proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._players.append(proc)
            if self._reaper is None or not self._reaper.is_alive():
                self._reaper = threading.Thread(target=self._reap, daemon=True, name="continue-audio-reaper")
                self._reaper.start()
            return True

    def _reap(self):
        while True:
            with self._lock:
                self._reap_locked()
                if not self._players:
                    self._reaper = None
                    return
            time.sleep(0.1)

    def close(self):
        with self._lock:
            self.closed = True
            for proc in self._players:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            self._players.clear()


_sound_players = _AudioPlayers()


def play_sound_file(path: Path, *, players=None) -> bool:
    """Play a local WAV file non-blockingly using OS native stdlib/audio player."""
    if not path or _is_unsafe_path(path) or not path.is_file() or path.suffix.lower() != ".wav":
        return False
    try:
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
        for player in ("pw-play", "paplay", "aplay"):
            exe = shutil.which(player)
            if exe:
                return (players if players is not None else _sound_players).play([exe, str(path)])
    except Exception:
        return False
    return False


def _load_win_toast_module():
    try:
        import trophy_toast_win
        return trophy_toast_win
    except ImportError:
        pass
    try:
        import importlib.util
        cand = Path(__file__).resolve().parents[2] / "pc" / "trophy_toast_win.py"
        if not cand.is_file() or _is_unsafe_path(cand):
            return None
        spec = importlib.util.spec_from_file_location("trophy_toast_win", cand)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules.setdefault("trophy_toast_win", mod)
        return mod
    except Exception:
        return None


def _default_win_toast(event: dict[str, Any], header: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        mod = _load_win_toast_module()
        if mod is None:
            return False
        return mod.show_windows_toast(
            event.get("name") or "",
            event.get("desc") or "",
            header=header,
            grade=event.get("grade") or "achievement",
            language=_active_lang(event.get("language")),
        )
    except Exception:
        return False


class TrophyWatcher:
    """Background daemon diffing local trophy unlock files and emitting rich toast events."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        extra_files: Optional[list[Path]] = None,
        rpcs3_roots: Optional[list[Path]] = None,
        shadps4_roots: Optional[list[Path]] = None,
        sound_enabled: bool = True,
        toast_enabled: bool = True,
        win_overlay_enabled: bool = True,
        settings_path: Optional[Path | str] = None,
        is_hidden_fn: Optional[Callable[[Optional[int], dict[str, Any]], bool]] = None,
        userdata_dirs_fn: Optional[Callable[[], list[Path]]] = None,
        on_unlock: Optional[Callable[[list[str]], None]] = None,
        on_toast: Optional[Callable[[dict[str, Any]], None]] = None,
        play_fn: Optional[Callable[[Path], bool]] = None,
        win_toast_fn: Optional[Callable[[dict[str, Any], str], bool]] = None,
        poll_interval: float = 0.5,
    ):
        self.data_dir = Path(data_dir)
        self.extra_files = [Path(p) for p in (extra_files or [])]
        self._rpcs3_roots = rpcs3_roots
        self._shadps4_roots = shadps4_roots
        self.sound_enabled = bool(sound_enabled)
        self.toast_enabled = bool(toast_enabled)
        self.win_overlay_enabled = bool(win_overlay_enabled)
        self._settings_path = Path(settings_path) if settings_path is not None else None
        self.is_hidden_fn = is_hidden_fn
        self.userdata_dirs_fn = userdata_dirs_fn
        self.on_unlock = on_unlock
        self.on_toast = on_toast
        self._players = _AudioPlayers()
        self.play_fn = play_fn or (lambda path: play_sound_file(path, players=self._players))
        self.win_toast_fn = win_toast_fn or _default_win_toast
        self.poll_interval = max(0.1, float(poll_interval))
        self._stop = threading.Event()
        self._wake = threading.Event()
        # None preserves source-driven cadence for non-UI consumers. The Deck
        # supplies running state, waking immediately on Steam lifetime events.
        self._game_running: Optional[bool] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._toasts: deque[tuple[float, dict[str, Any]]] = deque(maxlen=_MAX_PENDING_TOASTS)

    def set_game_running(self, running: bool) -> None:
        with self._lock:
            changed = self._game_running != bool(running)
            self._game_running = bool(running)
        if changed:
            self._wake.set()

    def configure(
        self,
        *,
        sound_enabled: Optional[bool] = None,
        toast_enabled: Optional[bool] = None,
        win_overlay_enabled: Optional[bool] = None,
        is_hidden_fn: Optional[Callable[[Optional[int], dict[str, Any]], bool]] = None,
        userdata_dirs_fn: Optional[Callable[[], list[Path]]] = None,
    ) -> None:
        with self._lock:
            if sound_enabled is not None:
                self.sound_enabled = bool(sound_enabled)
            if toast_enabled is not None:
                self.toast_enabled = bool(toast_enabled)
            if win_overlay_enabled is not None:
                self.win_overlay_enabled = bool(win_overlay_enabled)
            if is_hidden_fn is not None:
                self.is_hidden_fn = is_hidden_fn
            if userdata_dirs_fn is not None:
                self.userdata_dirs_fn = userdata_dirs_fn

    def _resolve_userdata_dirs(self) -> Optional[list[Path]]:
        with self._lock:
            fn = self.userdata_dirs_fn
        if fn is None:
            return None
        import non_steam_resolver as nsr
        merged: list[Path] = []
        seen: set[str] = set()
        try:
            custom = list(fn() or ())
        except Exception:
            custom = []
        for candidate in (*custom, *nsr._steam_userdata_dirs()):
            try:
                p = Path(candidate)
                key = os.path.normcase(str(p))
            except Exception:
                continue
            if key not in seen:
                seen.add(key)
                merged.append(p)
        return merged

    def _rpcs3_sfo_title_for_serial(self, serial: str) -> str:
        """Resolve a PS3 disc/digital serial (e.g. BLUS30428) to its PARAM.SFO TITLE."""
        return lt.rpcs3_sfo_title_for_serial(serial, roots_override=self._rpcs3_roots, data_dir=self.data_dir)

    def _matched_appids_for_emulator(
        self,
        title_id: str,
        game_title: str = "",
        emulator: str = "",
    ) -> list[int]:
        out: list[int] = []
        seen: set[int] = set()
        sfo_cache: dict[str, str] = {}
        try:
            from sfw import valid_appid
            import non_steam_resolver as nsr

            def _add(raw_aid: Any) -> None:
                if valid_appid(raw_aid):
                    aid_i = int(raw_aid)
                    if aid_i not in seen and len(out) < 32:
                        seen.add(aid_i)
                        out.append(aid_i)

            def _sfo_matches_title(serial: Any) -> bool:
                if emulator != "rpcs3" or not game_title or not isinstance(serial, str) or not serial:
                    return False
                key = serial.upper()
                if key not in sfo_cache:
                    sfo_cache[key] = self._rpcs3_sfo_title_for_serial(serial)
                sfo_title = sfo_cache[key]
                return bool(sfo_title and nsr.title_match_rank(game_title, sfo_title) > 0)

            # 1. Explicit user links (DATA/non_steam_links.json)
            links = nsr.load_user_links(self.data_dir)
            for k, v in links.items():
                if not isinstance(v, dict):
                    continue
                link_tid = v.get("title_id")
                link_emu = str(v.get("emulator") or "").lower()
                if title_id and link_tid and nsr.title_id_matches(title_id, link_tid, is_file=False):
                    _add(k)
                elif link_emu in ("", "rpcs3", "custom") and _sfo_matches_title(link_tid):
                    _add(k)

            # 2. Steam Non-Steam shortcuts.vdf (TitleID serial, display-title, or RPCS3 PARAM.SFO TITLE match)
            for sc in nsr.list_shortcuts(userdata_dirs=self._resolve_userdata_dirs()):
                if not isinstance(sc, dict):
                    continue
                appname = str(sc.get("appname") or "")
                haystack = " ".join((
                    str(sc.get("launch_options") or ""),
                    str(sc.get("exe") or ""),
                    appname,
                    " ".join(sc.get("tags") or ()),
                ))
                matched = False
                sc_tid = nsr.extract_title_id(haystack, emulator=emulator or None)
                if title_id and sc_tid and nsr.title_id_matches(title_id, sc_tid, is_file=False):
                    matched = True
                if not matched and game_title and appname and nsr.title_match_rank(game_title, appname) > 0:
                    matched = True
                if not matched and sc_tid and _sfo_matches_title(sc_tid):
                    matched = True
                if matched:
                    _add(sc.get("appid"))
                    _add(sc.get("computed_appid"))
        except Exception:
            pass
        return out

    def _is_event_sfw_hidden(self, event: dict[str, Any]) -> bool:
        """Suppress live toasts/sound/overlay for SFW-hidden or adult games (fail-closed on unreadable settings)."""
        if not isinstance(event, dict) or event.get("source") == "test":
            return False
        from sfw import is_adult_game, valid_appid
        cand_ids: list[int] = []
        raw_aid = event.get("appid")
        if valid_appid(raw_aid):
            cand_ids.append(int(raw_aid))
        for extra_aid in (event.get("matched_appids") or ()):
            if valid_appid(extra_aid) and int(extra_aid) not in cand_ids:
                cand_ids.append(int(extra_aid))
        tid = event.get("title_id")
        gtitle = str(event.get("game_title") or "")
        emu = str(event.get("source") or "")
        if "matched_appids" not in event and ((isinstance(tid, str) and tid) or gtitle):
            for extra_aid in self._matched_appids_for_emulator(
                tid if isinstance(tid, str) else "",
                game_title=gtitle,
                emulator=emu if emu in ("rpcs3", "shadps4") else "",
            ):
                if extra_aid not in cand_ids:
                    cand_ids.append(extra_aid)

        with self._lock:
            fn = self.is_hidden_fn
        if fn is not None:
            try:
                if cand_ids:
                    return any(bool(fn(aid, event)) for aid in cand_ids)
                return bool(fn(None, event))
            except Exception:
                return True

        # Standalone fallback: inspect settings.json next to data_dir (or its parent on PC).
        candidates = (
            [self._settings_path]
            if self._settings_path is not None
            else [self.data_dir / "settings.json", self.data_dir.parent / "settings.json"]
        )
        sp = next((p for p in candidates if os.path.lexists(str(p))), None)
        if sp is None:
            return False
        settings = None
        last_err: Optional[Exception] = None
        for attempt in range(5):
            try:
                if sp.is_symlink():
                    return True
                text = sp.read_text(encoding="utf-8-sig")
                if not text.strip():
                    return True
                parsed = json.loads(text)
                if not isinstance(parsed, dict):
                    return True
                settings = parsed
                last_err = None
                break
            except FileNotFoundError:
                return False
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except (OSError, ValueError, UnicodeDecodeError):
                return True
        if last_err is not None or settings is None:
            return True
        if settings.get("sfw_mode") is not True:
            return False
        if not cand_ids:
            return False
        about: dict[str, Any] = {}
        about_path = self.data_dir / "about.json"
        try:
            if about_path.is_file() and not about_path.is_symlink():
                parsed_about = json.loads(about_path.read_text(encoding="utf-8-sig"))
                if isinstance(parsed_about, dict):
                    about = parsed_about
        except (OSError, ValueError, UnicodeDecodeError):
            about = {}
        for aid in cand_ids:
            if is_adult_game(aid, {}, settings):
                return True
            s_aid = str(aid)
            if any(
                is_adult_game(aid, row, settings)
                for k, row in about.items()
                if k == s_aid or k.startswith(s_aid + ":")
            ):
                return True
        return False

    def _enqueue_toast(self, event: dict[str, Any], *, play_audio: bool = True, show_win: bool = True) -> None:
        if self._is_event_sfw_hidden(event):
            return
        lg = _active_lang()
        header = _HEADER_I18N.get(lg, _HEADER_I18N["en"])
        clean_event = {
            "id": str(event.get("id") or "")[:32],
            "game_title": str(event.get("game_title") or "")[:120],
            "name": str(event.get("name") or "")[:140],
            "desc": str(event.get("desc") or "")[:240],
            "grade": str(event.get("grade") or "achievement"),
            "source": str(event.get("source") or "pack"),
            "header": header,
            "language": lg,
            "unlocked_at": int(event.get("unlocked_at") or time.time()),
        }
        from sfw import valid_appid
        if valid_appid(event.get("appid")):
            clean_event["appid"] = int(event["appid"])
        m_aids = [int(x) for x in (event.get("matched_appids") or ()) if valid_appid(x)][:16]
        if m_aids:
            clean_event["matched_appids"] = list(dict.fromkeys(m_aids))
        raw_tid = event.get("title_id")
        if isinstance(raw_tid, str) and re.fullmatch(r"[A-Za-z0-9_-]{4,32}", raw_tid):
            clean_event["title_id"] = raw_tid
        if isinstance(event.get("icon_data_url"), str) and event["icon_data_url"].startswith("data:image/"):
            clean_event["icon_data_url"] = event["icon_data_url"]
        with self._lock:
            want_toast = self.toast_enabled
            want_sound = self.sound_enabled
            want_win = self.win_overlay_enabled
        if play_audio and want_sound:
            sound = find_steam_toast_sound(self.data_dir)
            if sound is not None:
                try:
                    self.play_fn(sound)
                except Exception:
                    pass
        win_ok = False
        if show_win and want_toast and want_win:
            try:
                win_ok = bool(self.win_toast_fn(clean_event, header))
            except Exception:
                win_ok = False
        clean_event["win_shown"] = win_ok
        if want_toast:
            with self._lock:
                self._toasts.append((time.monotonic(), clean_event))
        if self.on_toast is not None:
            try:
                self.on_toast(clean_event)
            except Exception:
                pass

    def pop_toasts(self) -> list[dict[str, Any]]:
        """Drain all non-expired pending trophy toast events."""
        now = time.monotonic()
        out: list[dict[str, Any]] = []
        with self._lock:
            while self._toasts:
                ts, ev = self._toasts.popleft()
                if now - ts <= _TOAST_TTL_SEC:
                    out.append(ev)
        return out

    def emit_test_toast(
        self,
        *,
        language: Optional[str] = None,
        force_sound: bool = True,
        force_win: bool = True,
        enqueue: bool = True,
    ) -> dict[str, Any]:
        """Emit a localized sample trophy toast for settings verification."""
        lg = _active_lang(language)
        name, desc = _TEST_TOAST_I18N.get(lg, _TEST_TOAST_I18N["en"])
        header = _HEADER_I18N.get(lg, _HEADER_I18N["en"])
        ev = {
            "id": "test_trophy",
            "game_title": "Continue?",
            "name": name,
            "desc": desc,
            "grade": "gold",
            "source": "test",
            "header": header,
            "language": lg,
            "unlocked_at": int(time.time()),
        }
        if force_sound:
            sound = find_steam_toast_sound(self.data_dir)
            if sound is not None:
                try:
                    self.play_fn(sound)
                except Exception:
                    pass
        win_ok = False
        if force_win:
            try:
                win_ok = bool(self.win_toast_fn(ev, header))
            except Exception:
                win_ok = False
        ev["win_shown"] = win_ok
        if enqueue:
            with self._lock:
                self._toasts.append((time.monotonic(), ev))
        if self.on_toast is not None:
            try:
                self.on_toast(ev)
            except Exception:
                pass
        return ev

    # ─── Snapshotting & real per-trophy diffing ──────────────────────────────

    def _scan_files(self) -> dict[str, tuple[str, int, int, Path]]:
        """Return {path_key: (kind, size, mtime_ns, root)} for all watched trophy files."""
        snap: dict[str, tuple[str, int, int, Path]] = {}

        # 1. Local trophy packs: DATA/trophies/*.log
        tdir = self.data_dir / "trophies"
        if not _is_unsafe_path(tdir, self.data_dir) and tdir.is_dir():
            try:
                for p in list(tdir.iterdir())[:_MAX_WATCHED_DIRS]:
                    if p.suffix.lower() == ".log" and not _is_unsafe_path(p, self.data_dir) and p.is_file():
                        st = p.stat()
                        snap[str(p)] = ("pack_log", st.st_size, int(st.st_mtime_ns), self.data_dir)
            except OSError:
                pass

        # 2. RPCS3 TROPUSR.DAT
        for root in lt._rpcs3_trophy_roots(self._rpcs3_roots, data_dir=self.data_dir):
            try:
                for folder in list(root.iterdir())[:_MAX_WATCHED_DIRS]:
                    if _is_unsafe_path(folder, root) or not folder.is_dir():
                        continue
                    usr = folder / "TROPUSR.DAT"
                    if not _is_unsafe_path(usr, root) and usr.is_file():
                        st = usr.stat()
                        snap[str(usr)] = ("rpcs3_usr", st.st_size, int(st.st_mtime_ns), root)
            except OSError:
                continue

        # 3. shadPS4 Xml/TROP.XML
        for root in lt._shadps4_trophy_roots(self._shadps4_roots, data_dir=self.data_dir):
            try:
                for folder in list(root.iterdir())[:_MAX_WATCHED_DIRS]:
                    if _is_unsafe_path(folder, root) or not folder.is_dir():
                        continue
                    for rel in (
                        Path("trophyfiles/trophy00/Xml/TROP.XML"),
                        Path("trophy00/Xml/TROP.XML"),
                        Path("Xml/TROP.XML"),
                        Path("TROP.XML"),
                    ):
                        cand = folder / rel
                        if not _is_unsafe_path(cand, root) and cand.is_file():
                            st = cand.stat()
                            snap[str(cand)] = ("shadps4_xml", st.st_size, int(st.st_mtime_ns), root)
                            break
            except OSError:
                continue

        # 4. Optional explicit extra files
        for p in self.extra_files[:64]:
            if not _is_unsafe_path(p) and p.is_file():
                try:
                    st = p.stat()
                    snap[str(p)] = ("extra", st.st_size, int(st.st_mtime_ns), p.parent)
                except OSError:
                    pass

        return snap

    def _read_unlocked_ids(self, path_str: str, kind: str, *, had_seen: bool = False) -> Optional[set[str]]:
        """Read unlocked trophy IDs; return None on transient I/O or truncated-file error."""
        p = Path(path_str)
        try:
            if kind == "pack_log":
                raw = bounded_read_bytes(p, max_bytes=lt._MAX_LOG_BYTES)
                if not raw.strip():
                    return None if had_seen else set()
                return set(lt.parse_unlock_log(raw).keys())
            if kind == "rpcs3_usr":
                raw = bounded_read_bytes(p, max_bytes=lt._MAX_TROPUSR_BYTES)
                return {str(tid) for tid in lt.parse_rpcs3_tropusr(raw, strict=True)}
            if kind == "shadps4_xml":
                raw = bounded_read_bytes(p, max_bytes=lt._MAX_XML_BYTES)
                if not raw.strip():
                    return None
                _title, items = lt._parse_trophy_xml(raw)
                if not items:
                    return None
                return {
                    tid for it in items if it.get("unlocked")
                    for tid in (lt.canonical_trophy_id(it.get("id")),) if tid
                }
            return set()
        except (OSError, ValueError):
            return None

    def _resolve_new_events(self, path_str: str, kind: str, root: Path, new_ids: set[str]) -> list[dict[str, Any]]:
        if not new_ids:
            return []
        p = Path(path_str)
        events: list[dict[str, Any]] = []
        lg = _active_lang()
        try:
            if kind == "pack_log":
                from sfw import valid_appid
                stem = p.stem
                pack_aid = int(stem) if valid_appid(stem) else None
                pack = lt.read_local_trophy_pack(self.data_dir, stem, language=lg, include_items=True) if stem.isdigit() else None
                if pack:
                    by_id = {
                        tid: it for it in (pack.get("items") or [])
                        for tid in (lt.canonical_trophy_id(it.get("id")),) if tid
                    }
                    for tid in sorted(new_ids):
                        it = by_id.get(lt.canonical_trophy_id(tid) or tid)
                        if it:
                            events.append({
                                "id": tid,
                                "appid": pack_aid,
                                "game_title": pack.get("title") or "",
                                "name": it.get("name") or f"Trophy #{tid}",
                                "desc": it.get("desc") or "",
                                "grade": it.get("grade") or "achievement",
                                "source": "pack",
                                "icon_data_url": it.get("icon_data_url"),
                                "unlocked_at": it.get("unlock_time") or int(time.time()),
                            })
                        else:
                            events.append({"id": tid, "appid": pack_aid, "name": f"Trophy #{tid}", "desc": "", "grade": "achievement", "source": "pack"})
                else:
                    for tid in sorted(new_ids):
                        events.append({"id": tid, "appid": pack_aid, "name": f"Trophy #{tid}", "desc": "", "grade": "achievement", "source": "pack"})
            elif kind == "rpcs3_usr":
                folder = p.parent
                res = lt.read_rpcs3_trophies(title_id=folder.name, language=lg, include_items=True, roots_override=[root])
                if res:
                    matched_aids = self._matched_appids_for_emulator(
                        folder.name, game_title=res.get("title") or "", emulator="rpcs3"
                    )
                    by_id = {
                        tid: it for it in (res.get("items") or [])
                        for tid in (lt.canonical_trophy_id(it.get("id")),) if tid
                    }
                    for tid in sorted(new_ids):
                        it = by_id.get(lt.canonical_trophy_id(tid) or tid)
                        if it:
                            events.append({
                                "id": tid,
                                "appid": matched_aids[0] if matched_aids else None,
                                "matched_appids": matched_aids,
                                "title_id": folder.name,
                                "game_title": res.get("title") or "",
                                "name": it.get("name") or f"Trophy #{tid}",
                                "desc": it.get("desc") or "",
                                "grade": it.get("grade") or "bronze",
                                "source": "rpcs3",
                                "icon_data_url": it.get("icon_data_url"),
                                "unlocked_at": it.get("unlock_time") or int(time.time()),
                            })
            elif kind == "shadps4_xml":
                # Find the top folder under root
                rel = p.relative_to(root)
                top_folder = rel.parts[0] if rel.parts else p.parent.name
                res = lt.read_shadps4_trophies(title_id=top_folder, language=lg, include_items=True, roots_override=[root])
                if res:
                    matched_aids = self._matched_appids_for_emulator(
                        top_folder, game_title=res.get("title") or "", emulator="shadps4"
                    )
                    by_id = {
                        tid: it for it in (res.get("items") or [])
                        for tid in (lt.canonical_trophy_id(it.get("id")),) if tid
                    }
                    for tid in sorted(new_ids):
                        it = by_id.get(lt.canonical_trophy_id(tid) or tid)
                        if it:
                            events.append({
                                "id": tid,
                                "appid": matched_aids[0] if matched_aids else None,
                                "matched_appids": matched_aids,
                                "title_id": top_folder,
                                "game_title": res.get("title") or "",
                                "name": it.get("name") or f"Trophy #{tid}",
                                "desc": it.get("desc") or "",
                                "grade": it.get("grade") or "bronze",
                                "source": "shadps4",
                                "icon_data_url": it.get("icon_data_url"),
                                "unlocked_at": it.get("unlock_time") or int(time.time()),
                            })
        except Exception:
            pass
        return events

    def _loop(self, stop) -> None:
        seen_files = self._scan_files()
        seen_ids: dict[str, set[str]] = {}
        seeded: set[str] = set()
        inactive = OrderedDict()
        history_pruned = False
        for k, info in seen_files.items():
            # Do not seed an empty (0 B) pack_log at startup: a writer holding O_TRUNC
            # mid-rewrite must seed its baseline on the first non-empty write instead of
            # emitting a false toast storm for old trophies.
            if info[0] == "pack_log" and info[1] == 0:
                seen_ids[k] = set()
                continue
            initial = self._read_unlocked_ids(k, info[0], had_seen=(info[0] == "pack_log"))
            if initial is not None:
                seen_ids[k] = initial
                seeded.add(k)
            else:
                seen_ids[k] = set()
        while not stop.is_set():
            with self._lock:
                running = self._game_running
            delay = self.poll_interval if running or (running is None and seen_files) else max(15.0, self.poll_interval)
            self._wake.wait(delay)
            self._wake.clear()
            if stop.is_set():
                break
            now_files = self._scan_files()
            if stop.is_set():
                break
            next_seen_files = dict(now_files)
            returning_paths = now_files.keys() & inactive.keys()
            for returning in returning_paths:
                inactive.pop(returning)
            for missing in seen_ids.keys() - now_files.keys():
                if missing not in inactive:
                    inactive[missing] = None
            while len(inactive) > _MAX_INACTIVE_PATHS:
                stale, _ = inactive.popitem(last=False)
                seen_ids.pop(stale, None)
                seeded.discard(stale)
                history_pruned = True
            changed_names: list[str] = []
            for path_str, (kind, sz, mt, root) in now_files.items():
                returning = path_str in returning_paths
                prev = seen_files.get(path_str)
                if prev is None and path_str not in seen_ids and sz == 0:
                    # An empty log observed after startup has a known empty baseline,
                    # even after pruning. Its first write is a delta, not old history.
                    seen_ids[path_str] = set()
                    seeded.add(path_str)
                    continue
                # Once history was evicted, an unknown non-empty path could be an
                # old log returning. Seed it conservatively rather than replaying
                # its entire history. Retained paths still report genuine deltas.
                reseed = prev is None and path_str not in seen_ids and history_pruned
                if (prev is not None and path_str not in seeded) or reseed:
                    if kind == "pack_log" and sz == 0:
                        if prev is not None:
                            next_seen_files[path_str] = prev
                        else:
                            next_seen_files.pop(path_str, None)
                        continue
                    base = self._read_unlocked_ids(path_str, kind, had_seen=(kind == "pack_log"))
                    if base is not None:
                        seen_ids[path_str] = base
                        seeded.add(path_str)
                    else:
                        if prev is not None:
                            next_seen_files[path_str] = prev
                        else:
                            next_seen_files.pop(path_str, None)
                    continue
                is_new_file = prev is None and sz > 0
                is_updated = prev is not None and (sz != prev[1] or mt != prev[2])
                if not (is_new_file or is_updated):
                    continue
                old_set = seen_ids.get(path_str, set())
                new_set = self._read_unlocked_ids(path_str, kind, had_seen=bool(old_set))
                if new_set is None:
                    # Preserve prior baseline and retry next tick; never reset seen_ids on read lock or O_TRUNC.
                    if prev is not None:
                        next_seen_files[path_str] = prev
                    else:
                        next_seen_files.pop(path_str, None)
                    continue
                seeded.add(path_str)
                # Monotonic union: partial/mid-write reads never shrink seen_ids and cause false toast storms.
                seen_ids[path_str] = old_set | new_set
                delta = new_set - old_set
                if delta:
                    events = self._resolve_new_events(path_str, kind, root, delta)
                    visible_events = [ev for ev in events if not self._is_event_sfw_hidden(ev)]
                    if visible_events:
                        changed_names.append(Path(path_str).name)
                        # Cap burst per tick to avoid flooding on bulk import
                        for idx, ev in enumerate(visible_events[:5]):
                            self._enqueue_toast(ev, play_audio=(idx == 0), show_win=(idx == 0))
                elif kind == "extra" and not returning and (is_new_file or (prev is not None and sz > prev[1])):
                    extra_ev = {"id": "unlock", "name": _HEADER_I18N.get(_active_lang(), "Trophy Unlocked"), "desc": "", "grade": "achievement", "source": "extra"}
                    if not self._is_event_sfw_hidden(extra_ev):
                        changed_names.append(Path(path_str).name)
                        self._enqueue_toast(extra_ev, play_audio=True, show_win=True)
            seen_files = next_seen_files
            if changed_names and self.on_unlock is not None:
                try:
                    self.on_unlock(changed_names)
                except Exception:
                    pass

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return not self._stop.is_set()
            self._stop = threading.Event()
            if self._players.closed:
                self._players = _AudioPlayers()
            self._wake.clear()
            self._thread = threading.Thread(target=self._loop, args=(self._stop,), daemon=True, name="continue-trophy-watcher")
            self._thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            self._wake.set()
            th = self._thread
            players = self._players
        players.close()
        if th is not None and th.is_alive() and th is not threading.current_thread():
            th.join(timeout=2.0)
        with self._lock:
            if self._thread is th and th is not None and not th.is_alive():
                self._thread = None

    @property
    def active(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()
