"""Optional local trophy unlock sound watcher (stdlib-only, zero bundled audio).

Watches local trophy unlock files (DATA/trophies/*.log, RPCS3 TROPUSR.DAT,
shadPS4 TROP.XML) when opt-in ``trophy_sound_enabled`` is True and plays
Steam's own local achievement toast sound (or an optional user-placed
``DATA/trophy_sound.wav``). Never raises, stops cleanly on unload.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

from non_steam_resolver import _is_unsafe_path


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


def play_sound_file(path: Path) -> bool:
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
                subprocess.Popen(
                    [exe, str(path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
    except Exception:
        return False
    return False


class TrophyWatcher:
    """Background daemon polling local trophy unlock files for growth/updates."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        extra_files: Optional[list[Path]] = None,
        on_unlock: Optional[Callable[[list[str]], None]] = None,
        play_fn: Optional[Callable[[Path], bool]] = None,
        poll_interval: float = 0.5,
    ):
        self.data_dir = Path(data_dir)
        self.extra_files = [Path(p) for p in (extra_files or [])]
        self.on_unlock = on_unlock
        self.play_fn = play_fn or play_sound_file
        self.poll_interval = max(0.1, float(poll_interval))
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _snapshot(self) -> dict[str, tuple[int, int]]:
        snap: dict[str, tuple[int, int]] = {}
        tdir = self.data_dir / "trophies"
        if not _is_unsafe_path(tdir, self.data_dir) and tdir.is_dir():
            try:
                for p in list(tdir.iterdir())[:128]:
                    if p.suffix.lower() == ".log" and not _is_unsafe_path(p, self.data_dir) and p.is_file():
                        st = p.stat()
                        snap[str(p)] = (st.st_size, int(st.st_mtime_ns))
            except OSError:
                pass
        for p in self.extra_files[:64]:
            if not _is_unsafe_path(p) and p.is_file():
                try:
                    st = p.stat()
                    snap[str(p)] = (st.st_size, int(st.st_mtime_ns))
                except OSError:
                    pass
        return snap

    def _loop(self) -> None:
        seen = self._snapshot()
        while not self._stop.is_set():
            if self._stop.wait(self.poll_interval):
                break
            now = self._snapshot()
            changed = [
                Path(k).name
                for k, (sz, mt) in now.items()
                if k in seen and (sz > seen[k][0] or (sz == seen[k][0] and mt > seen[k][1]))
                or (k not in seen and sz > 0)
            ]
            seen = now
            if changed:
                sound = find_steam_toast_sound(self.data_dir)
                if sound is not None:
                    try:
                        self.play_fn(sound)
                    except Exception:
                        pass
                if self.on_unlock is not None:
                    try:
                        self.on_unlock(changed)
                    except Exception:
                        pass

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="continue-trophy-watcher")
            self._thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            th = self._thread
            self._thread = None
        if th is not None and th.is_alive():
            th.join(timeout=2.0)

    @property
    def active(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()
