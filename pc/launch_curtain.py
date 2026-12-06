"""Universal PS5-style Launch Curtain for Steam Big Picture on Windows (pure stdlib).

Opt-in feature (OFF by default). When enabled and a user launches ANY game from
Steam Big Picture, Steam CEF captures the current live background frame (video or
hero art) as a compact 24-bit BMP and hands off to a topmost, click-through,
non-focus-stealing Win32 layered window. As soon as any new fullscreen/large game
window appears and settles (or after a strict safety timeout), the curtain
smoothly crossfades (alpha 255 -> 0) directly into the game.

Zero external dependencies (pure ctypes Win32 GDI/User32), zero process injection,
zero focus stealing, strictly read-only.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import logging
import os
import struct
import threading
import time
from typing import Any, Optional

log = logging.getLogger("continue_pc.curtain")

MAX_BMP_BYTES = 8 * 1024 * 1024
MAX_BMP_DIM = 1920
_IGNORED_EXES = frozenset({
    "steam.exe", "steamwebhelper.exe", "steamservice.exe", "gameoverlayui.exe",
    "explorer.exe", "dwm.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "searchhost.exe", "textinputhost.exe", "applicationframehost.exe", "taskmgr.exe",
    "python.exe", "pythonw.exe", "conhost.exe", "cmd.exe", "powershell.exe",
})

_LOCK = threading.Lock()
_ACTIVE_STOP: Optional[threading.Event] = None
_ACTIVE_THREAD: Optional[threading.Thread] = None
_CLASS_REGISTERED = False
_CLASS_NAME = "ContinueUniversalLaunchCurtainWnd"
_PAINT_STATE: dict[int, tuple[Optional[tuple[int, int, bytes, bytes]], str, int, int]] = {}
_GLOBAL_WNDPROC = None


def _ensure_wnd_class():
    global _CLASS_REGISTERED, _GLOBAL_WNDPROC
    if _CLASS_REGISTERED or os.name != "nt":
        return _CLASS_REGISTERED
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    kernel32 = ctypes.windll.kernel32
    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

    class PAINTSTRUCT(ctypes.Structure):
        _fields_ = [
            ("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT),
            ("fRestore", wt.BOOL), ("fIncUpdate", wt.BOOL), ("rgbReserved", ctypes.c_byte * 32),
        ]

    def _wnd_proc(hwnd, msg, wp, lp):
        if msg == 0x000F:  # WM_PAINT
            ps = PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            if hdc:
                try:
                    state = _PAINT_STATE.get(int(hwnd))
                    parsed_bmp, title, mon_w, mon_h = state if state else (None, "", 1920, 1080)
                    if parsed_bmp is not None:
                        bw, bh, bmi_hdr, pixels = parsed_bmp
                        gdi32.SetStretchBltMode(hdc, 4)  # HALFTONE
                        gdi32.StretchDIBits(
                            hdc, 0, 0, mon_w, mon_h, 0, 0, bw, bh,
                            pixels, bmi_hdr, 0, 0x00CC0020,
                        )
                    else:
                        brush = gdi32.CreateSolidBrush(0x001B140E)
                        rc = wt.RECT(0, 0, mon_w, mon_h)
                        user32.FillRect(hdc, ctypes.byref(rc), brush)
                        gdi32.DeleteObject(brush)
                        if title:
                            gdi32.SetBkMode(hdc, 1)
                            gdi32.SetTextColor(hdc, 0x00F2ECE4)
                            hfont = gdi32.CreateFontW(
                                -max(28, mon_h // 24), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
                            )
                            old_f = gdi32.SelectObject(hdc, hfont) if hfont else None
                            user32.DrawTextW(hdc, title[:80], -1, ctypes.byref(rc), 0x25)
                            if old_f:
                                gdi32.SelectObject(hdc, old_f)
                            if hfont:
                                gdi32.DeleteObject(hfont)
                finally:
                    user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == 0x0014:  # WM_ERASEBKGND
            return 1
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE),
            ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
            ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON),
        ]

    _GLOBAL_WNDPROC = WNDPROC(_wnd_proc)
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = _GLOBAL_WNDPROC
    wc.hInstance = hinst
    wc.lpszClassName = _CLASS_NAME
    if user32.RegisterClassExW(ctypes.byref(wc)):
        _CLASS_REGISTERED = True
    return _CLASS_REGISTERED


def parse_bmp24(bmp_bytes: bytes) -> Optional[tuple[int, int, bytes, bytes]]:
    """Validate and unpack an uncompressed 24-bit Windows BMP -> (w, h, bmi_header, pixels)."""
    if not isinstance(bmp_bytes, (bytes, bytearray)) or len(bmp_bytes) < 54 or len(bmp_bytes) > MAX_BMP_BYTES:
        return None
    if bmp_bytes[:2] != b"BM":
        return None
    pixel_off = struct.unpack_from("<I", bmp_bytes, 10)[0]
    dib_sz = struct.unpack_from("<I", bmp_bytes, 14)[0]
    if dib_sz < 40 or pixel_off < 14 + dib_sz or pixel_off >= len(bmp_bytes):
        return None
    w, h_raw, planes, bpp, comp = struct.unpack_from("<iiHHI", bmp_bytes, 18)
    h = abs(h_raw)
    if planes != 1 or bpp != 24 or comp != 0:
        return None
    if not (16 <= w <= MAX_BMP_DIM and 16 <= h <= MAX_BMP_DIM):
        return None
    row_stride = ((w * 3 + 3) // 4) * 4
    expected = row_stride * h
    if pixel_off + expected > len(bmp_bytes):
        return None
    bmi_hdr = bytes(bmp_bytes[14:54])
    pixels = bytes(bmp_bytes[pixel_off : pixel_off + expected])
    return w, h, bmi_hdr, pixels


def decode_bmp_b64(b64_text: Any) -> Optional[bytes]:
    if not isinstance(b64_text, str) or not b64_text:
        return None
    if len(b64_text) > (MAX_BMP_BYTES * 4) // 3 + 64:
        return None
    s = b64_text.strip()
    if s.startswith("data:"):
        idx = s.find(",")
        if idx < 0:
            return None
        s = s[idx + 1 :]
    try:
        raw = base64.b64decode(s, validate=True)
    except Exception:
        return None
    return raw if parse_bmp24(raw) is not None else None


def _snapshot_large_windows(min_w: int = 640, min_h: int = 360) -> set[int]:
    """Return HWNDs of currently visible large top-level windows (Windows only)."""
    if os.name != "nt":
        return set()
    user32 = ctypes.windll.user32
    found: set[int] = set()
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        rc = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            if (rc.right - rc.left) >= min_w and (rc.bottom - rc.top) >= min_h:
                found.add(int(hwnd))
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found


def _hwnd_exe_name(hwnd: int) -> str:
    if os.name != "nt":
        return ""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    if not pid.value or pid.value == os.getpid():
        return "self"
    hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        sz = ctypes.c_ulong(520)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def _find_new_game_window(baseline: set[int], own_hwnd: int) -> Optional[int]:
    for hwnd in _snapshot_large_windows():
        if hwnd == own_hwnd or hwnd in baseline:
            continue
        exe = _hwnd_exe_name(hwnd)
        if exe and exe != "self" and exe not in _IGNORED_EXES:
            return hwnd
    return None


def _run_curtain_win32(
    bmp_bytes: Optional[bytes],
    title: str,
    max_wait_s: float,
    settle_s: float,
    fade_s: float,
    preview_only: bool,
    stop_ev: threading.Event,
) -> None:
    if os.name != "nt":
        return
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    with _LOCK:
        if not _ensure_wnd_class():
            return

    parsed_bmp = parse_bmp24(bmp_bytes) if bmp_bytes else None
    mon_w = int(user32.GetSystemMetrics(0) or 1920)
    mon_h = int(user32.GetSystemMetrics(1) or 1080)
    baseline = set() if preview_only else _snapshot_large_windows()

    hinst = kernel32.GetModuleHandleW(None)
    ex_style = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
    style = 0x80000000  # WS_POPUP
    hwnd = user32.CreateWindowExW(
        ex_style, _CLASS_NAME, "", style, 0, 0, mon_w, mon_h, None, None, hinst, None
    )
    if not hwnd:
        return
    _PAINT_STATE[int(hwnd)] = (parsed_bmp, title, mon_w, mon_h)
    try:
        user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)  # LWA_ALPHA
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.UpdateWindow(hwnd)

        def _pump():
            msg = wt.MSG()
            while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

        # Smooth fade-in (0.28s)
        t_in = time.monotonic()
        while not stop_ev.is_set():
            el = time.monotonic() - t_in
            a = min(255, int(round(255.0 * min(1.0, el / 0.28))))
            user32.SetLayeredWindowAttributes(hwnd, 0, a, 2)
            _pump()
            if el >= 0.28:
                break
            time.sleep(0.014)

        # Hold until new game window appears & settles, or max_wait_s expires
        t_hold = time.monotonic()
        game_seen_at: Optional[float] = None
        while not stop_ev.is_set():
            _pump()
            now_m = time.monotonic()
            if preview_only:
                if (now_m - t_hold) >= max_wait_s:
                    break
            else:
                if (now_m - t_hold) >= max_wait_s:
                    break
                if game_seen_at is None and (now_m - t_hold) >= 0.8:
                    if _find_new_game_window(baseline, int(hwnd)) is not None:
                        game_seen_at = now_m
                elif game_seen_at is not None and (now_m - game_seen_at) >= settle_s:
                    break
            time.sleep(0.05)

        # Smooth crossfade out (alpha 255 -> 0)
        t_out = time.monotonic()
        dur = max(0.15, float(fade_s))
        while True:
            el = time.monotonic() - t_out
            frac = max(0.0, 1.0 - el / dur)
            user32.SetLayeredWindowAttributes(hwnd, 0, int(round(255.0 * frac)), 2)
            _pump()
            if el >= dur:
                break
            time.sleep(0.014)
    finally:
        _PAINT_STATE.pop(int(hwnd), None)
        try:
            user32.DestroyWindow(hwnd)
        except Exception:
            pass


def dismiss() -> None:
    global _ACTIVE_STOP, _ACTIVE_THREAD
    with _LOCK:
        if _ACTIVE_STOP is not None:
            _ACTIVE_STOP.set()
        _ACTIVE_STOP = None
        _ACTIVE_THREAD = None


def start_curtain(
    *,
    bmp_b64: Optional[str] = None,
    title: str = "",
    max_wait_s: float = 9.0,
    settle_s: float = 1.4,
    fade_s: float = 0.55,
    preview_only: bool = False,
) -> dict[str, Any]:
    """Start a non-blocking Win32 launch transition curtain. Pure no-op on non-Windows."""
    if os.name != "nt":
        return {"ok": True, "supported": False, "started": False}
    bmp = decode_bmp_b64(bmp_b64) if bmp_b64 else None
    clean_title = "".join(ch for ch in str(title or "") if ord(ch) >= 32).strip()[:80]
    mw = max(0.8, min(14.0, float(max_wait_s)))
    st = max(0.4, min(4.0, float(settle_s)))
    fd = max(0.2, min(1.5, float(fade_s)))
    dismiss()
    stop_ev = threading.Event()
    th = threading.Thread(
        target=_run_curtain_win32,
        args=(bmp, clean_title, mw, st, fd, bool(preview_only), stop_ev),
        name="continue-launch-curtain",
        daemon=True,
    )
    with _LOCK:
        global _ACTIVE_STOP, _ACTIVE_THREAD
        _ACTIVE_STOP = stop_ev
        _ACTIVE_THREAD = th
    th.start()
    return {"ok": True, "supported": True, "started": True, "has_frame": bmp is not None}
