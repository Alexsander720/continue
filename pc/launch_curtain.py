"""Universal PS5-style Launch Curtain for Desktop Steam and Big Picture (pure stdlib).

Opt-in feature (OFF by default). When enabled and a user launches ANY game from
Desktop Steam or Big Picture, Steam CEF captures the current background frame (video or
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
import math
import ntpath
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
    "beservice.exe", "crashpad_handler.exe", "epicwebhelper.exe", "upc.exe",
    "eadesktop.exe", "ealauncher.exe", "easteamproxy.exe", "ubisoftconnect.exe",
    "battle.net.exe", "launcher.exe",
})
_IGNORED_PREFIXES = ("easyanticheat", "r5apex_eac")

_LOCK = threading.Lock()
_PAINT_LOCK = threading.Lock()
_ACTIVE_STOP: Optional[threading.Event] = None
_ACTIVE_THREAD: Optional[threading.Thread] = None
_CLASS_REGISTERED = False
_CLASS_NAME = "ContinueUniversalLaunchCurtainWnd"
_PAINT_STATE: dict[int, tuple[Optional[tuple[int, int, bytes, bytes]], str, int, int]] = {}
_PAINT_CACHE: dict[int, tuple[Any, Any, Any]] = {}
_GLOBAL_WNDPROC = None
_WIN32_APIS: Optional[tuple[Any, Any, Any]] = None


def _get_win32() -> tuple[Any, Any, Any]:
    """Return module-private WinDLL handles with explicit 64-bit-safe argtypes/restypes.

    Never mutates the global ``ctypes.windll.*`` singletons so other Win32 ctypes
    modules in the same process (e.g. ``pc/trophy_toast_win.py``) cannot collide on
    local ``WNDCLASSEXW`` / ``PAINTSTRUCT`` structure types.
    """
    global _WIN32_APIS
    if _WIN32_APIS is not None:
        return _WIN32_APIS
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassExW.restype = wt.ATOM
    user32.CreateWindowExW.argtypes = [
        wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
    ]
    user32.CreateWindowExW.restype = wt.HWND
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.DestroyWindow.restype = wt.BOOL
    user32.BeginPaint.argtypes = [wt.HWND, ctypes.c_void_p]
    user32.BeginPaint.restype = wt.HDC
    user32.EndPaint.argtypes = [wt.HWND, ctypes.c_void_p]
    user32.EndPaint.restype = wt.BOOL
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
    user32.FillRect.restype = ctypes.c_int
    user32.DrawTextW.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT]
    user32.DrawTextW.restype = ctypes.c_int
    user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, ctypes.c_ubyte, wt.DWORD]
    user32.SetLayeredWindowAttributes.restype = wt.BOOL
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wt.BOOL
    user32.UpdateWindow.argtypes = [wt.HWND]
    user32.UpdateWindow.restype = wt.BOOL
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
    user32.PeekMessageW.restype = wt.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.TranslateMessage.restype = wt.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsWindowVisible.restype = wt.BOOL
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsIconic.restype = wt.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wt.HWND
    user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    user32.MonitorFromWindow.restype = wt.HANDLE
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(wt.RECT), wt.DWORD]
    user32.MonitorFromRect.restype = wt.HANDLE
    user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.c_void_p]
    user32.GetMonitorInfoW.restype = wt.BOOL
    try:
        user32.SetThreadDpiAwarenessContext.argtypes = [wt.HANDLE]
        user32.SetThreadDpiAwarenessContext.restype = wt.HANDLE
    except AttributeError:
        pass  # Pre-Windows 10: leave the host's DPI context alone.
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
    user32.EnumWindows.restype = wt.BOOL

    gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
    gdi32.SetStretchBltMode.restype = ctypes.c_int
    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
    gdi32.BitBlt.restype = wt.BOOL
    gdi32.SetBrushOrgEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    gdi32.SetBrushOrgEx.restype = wt.BOOL
    gdi32.StretchDIBits.argtypes = [
        wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, wt.UINT, wt.DWORD,
    ]
    gdi32.StretchDIBits.restype = ctypes.c_int
    gdi32.CreateSolidBrush.argtypes = [wt.COLORREF]
    gdi32.CreateSolidBrush.restype = wt.HBRUSH
    gdi32.CreateFontW.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.LPCWSTR,
    ]
    gdi32.CreateFontW.restype = wt.HFONT
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
    gdi32.SetBkMode.restype = ctypes.c_int
    gdi32.SetTextColor.argtypes = [wt.HDC, wt.COLORREF]
    gdi32.SetTextColor.restype = wt.COLORREF

    kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wt.HMODULE
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    kernel32.QueryFullProcessImageNameW.restype = wt.BOOL
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.restype = wt.BOOL

    _WIN32_APIS = (user32, gdi32, kernel32)
    return _WIN32_APIS


def _ensure_wnd_class():
    global _CLASS_REGISTERED, _GLOBAL_WNDPROC
    if _CLASS_REGISTERED or os.name != "nt":
        return _CLASS_REGISTERED
    user32, gdi32, kernel32 = _get_win32()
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
                    with _PAINT_LOCK:
                        state = _PAINT_STATE.get(int(hwnd))
                        cache = _PAINT_CACHE.get(int(hwnd))
                    parsed_bmp, title, mon_w, mon_h = state if state else (None, "", 1920, 1080)
                    if not cache or not gdi32.BitBlt(hdc, 0, 0, mon_w, mon_h, cache[0], 0, 0, 0x00CC0020):
                        _draw_frame(user32, gdi32, hdc, parsed_bmp, title, mon_w, mon_h)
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

    cb = WNDPROC(_wnd_proc)
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = cb
    wc.hInstance = hinst
    wc.lpszClassName = _CLASS_NAME
    atom = user32.RegisterClassExW(ctypes.byref(wc))
    if atom:
        _GLOBAL_WNDPROC = cb
        _CLASS_REGISTERED = True
    elif ctypes.get_last_error() == 1410:  # ERROR_CLASS_ALREADY_EXISTS: preserve original callback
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
    # Always synthesize a canonical 40-byte BITMAPINFOHEADER (biSize=40, biClrUsed=0)
    # so GDI StretchDIBits never reads past the 40-byte buffer on BITMAPV4/V5HEADER inputs.
    bmi_hdr = struct.pack("<IiiHHIIiiII", 40, w, h_raw, 1, 24, 0, expected, 0, 0, 0, 0)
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


def validate_monitor_rect(value: Any) -> Optional[dict[str, int]]:
    """Bound untrusted browser coordinates; Win32 resolves the actual monitor bounds."""
    if not isinstance(value, dict):
        return None
    result = {}
    for key in ("x", "y", "w", "h"):
        n = value.get(key)
        if isinstance(n, bool) or not isinstance(n, (int, float)):
            return None
        if abs(n) > 131072 or not math.isfinite(n):
            return None
        result[key] = int(round(n))
    if not (16 <= result["w"] <= 32768 and 16 <= result["h"] <= 32768):
        return None
    return result


def _resolve_monitor_rect(user32, monitor_rect=None) -> tuple[int, int, int, int]:
    """Resolve native full bounds, preferring Steam's HWND over CSS/DPI-scaled hints.

    Called in the curtain worker's per-monitor-aware DPI context. Never changes
    process DPI awareness or the foreground window.
    """
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                    ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

    try:
        hwnd = user32.GetForegroundWindow()
        monitor = None
        if hwnd and _hwnd_exe_name(int(hwnd)) in {"steam.exe", "steamwebhelper.exe"}:
            monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        hint = validate_monitor_rect(monitor_rect)
        if not monitor and hint:
            rc = wt.RECT(hint["x"], hint["y"], hint["x"] + hint["w"], hint["y"] + hint["h"])
            monitor = user32.MonitorFromRect(ctypes.byref(rc), 2)
        if not monitor:
            monitor = user32.MonitorFromWindow(None, 1)  # MONITOR_DEFAULTTOPRIMARY
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            rc = info.rcMonitor
            bounds = validate_monitor_rect({"x": rc.left, "y": rc.top,
                                            "w": rc.right - rc.left, "h": rc.bottom - rc.top})
            if bounds:
                return tuple(bounds[k] for k in ("x", "y", "w", "h"))
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    return (0, 0, int(user32.GetSystemMetrics(0) or 1920), int(user32.GetSystemMetrics(1) or 1080))


def _cover_crop(sw: int, sh: int, dw: int, dh: int) -> tuple[int, int, int, int]:
    """Centered source crop for cover, to the nearest source pixel (no stretching)."""
    if min(sw, sh, dw, dh) <= 0:
        raise ValueError("Invalid image dimensions")
    if sw * dh > sh * dw:
        cw, ch = max(1, round(sh * dw / dh)), sh
    else:
        cw, ch = sw, max(1, round(sw * dh / dw))
    return (sw - cw) // 2, (sh - ch) // 2, cw, ch


def _blit_cover(gdi32, hdc, parsed_bmp, mon_w, mon_h) -> bool:
    if parsed_bmp is None:
        return False
    try:
        bw, bh, bmi_hdr, pixels = parsed_bmp
        sx, sy, cw, ch = _cover_crop(bw, bh, mon_w, mon_h)
        gdi32.SetStretchBltMode(hdc, 4)  # HALFTONE requires resetting brush origin.
        gdi32.SetBrushOrgEx(hdc, 0, 0, None)
        result = gdi32.StretchDIBits(hdc, 0, 0, mon_w, mon_h, sx, sy, cw, ch,
                                    pixels, bmi_hdr, 0, 0x00CC0020)
        return result not in (0, -1, 0xFFFFFFFF)
    except (ValueError, TypeError, OSError):
        return False


def _draw_frame(user32, gdi32, hdc, parsed_bmp, title, width, height):
    if _blit_cover(gdi32, hdc, parsed_bmp, width, height):
        return
    rc = wt.RECT(0, 0, width, height)
    brush = gdi32.CreateSolidBrush(0x001B140E)
    try:
        user32.FillRect(hdc, ctypes.byref(rc), brush)
    finally:
        if brush:
            gdi32.DeleteObject(brush)
    if title:
        gdi32.SetBkMode(hdc, 1)
        gdi32.SetTextColor(hdc, 0x00F2ECE4)
        font = gdi32.CreateFontW(-max(28, height // 24), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
        old = None
        try:
            if font:
                old = gdi32.SelectObject(hdc, font)
            user32.DrawTextW(hdc, title[:80], -1, ctypes.byref(rc), 0x0825)
        finally:
            try:
                if old and old != wt.HGDIOBJ(-1).value:
                    gdi32.SelectObject(hdc, old)
            finally:
                if font:
                    gdi32.DeleteObject(font)


def _delete_frame_cache(gdi32, cache):
    if cache:
        dc, bitmap, old = cache
        try:
            if old:
                gdi32.SelectObject(dc, old)
        finally:
            try:
                if bitmap:
                    gdi32.DeleteObject(bitmap)
            finally:
                gdi32.DeleteDC(dc)


def _create_frame_cache(user32, gdi32, hwnd, parsed_bmp, title, width, height):
    """Scale and compose once while hidden; WM_PAINT only copies the finished frame."""
    screen = user32.GetDC(hwnd)
    if not screen:
        return None
    dc = bitmap = old = None
    ready = False
    try:
        dc = gdi32.CreateCompatibleDC(screen)
        if not dc:
            return None
        bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
        if not bitmap:
            return None
        old = gdi32.SelectObject(dc, bitmap)
        if not old or old == wt.HGDIOBJ(-1).value:
            old = None
            return None
        _draw_frame(user32, gdi32, dc, parsed_bmp, title, width, height)
        ready = True
        return dc, bitmap, old
    finally:
        try:
            user32.ReleaseDC(hwnd, screen)
        finally:
            if dc and not ready:
                _delete_frame_cache(gdi32, (dc, bitmap, old))


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4.0 * t ** 3 if t < 0.5 else 1.0 - (-2.0 * t + 2.0) ** 3 / 2.0


_DWM_API = None
_DWM_CHECKED = False


def _is_cloaked(hwnd: int) -> bool:
    global _DWM_API, _DWM_CHECKED
    if not _DWM_CHECKED:
        try:
            dll = ctypes.WinDLL("dwmapi", use_last_error=True)
            api = dll.DwmGetWindowAttribute
            api.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
            api.restype = ctypes.c_long  # HRESULT
            _DWM_API = api
        except (AttributeError, OSError):
            _DWM_API = None
        _DWM_CHECKED = True
    if _DWM_API is not None:
        cloaked = wt.DWORD()
        try:
            if _DWM_API(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0:
                return bool(cloaked.value)
        except OSError:
            pass
    return False


def _substantial_window(rc, monitor_rect) -> bool:
    mx, my, mw, mh = monitor_rect
    # Measure only the portion on the curtain's monitor, not a neighbouring TV.
    w = max(0, min(rc.right, mx + mw) - max(rc.left, mx))
    h = max(0, min(rc.bottom, my + mh) - max(rc.top, my))
    return w * h >= mw * mh * 0.45 or (w >= 960 and h >= 540)


def _snapshot_large_windows(min_w: int = 640, min_h: int = 360, *, monitor_rect=None) -> set[int]:
    """Visible, non-minimized, non-cloaked substantial top-level windows."""
    if os.name != "nt":
        return set()
    user32, _gdi32, _kernel32 = _get_win32()
    found: set[int] = set()
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or _is_cloaked(hwnd):
            return 1
        rc = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            if (_substantial_window(rc, monitor_rect) if monitor_rect else
                    (rc.right - rc.left) >= min_w and (rc.bottom - rc.top) >= min_h):
                found.add(int(hwnd))
        return 1

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found


def _hwnd_exe_name(hwnd: int) -> str:
    if os.name != "nt":
        return ""
    user32, _gdi32, kernel32 = _get_win32()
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


def _ignored_exe(exe: str) -> bool:
    name = ntpath.basename(exe).lower()
    return name in _IGNORED_EXES or name == "self" or name.startswith(_IGNORED_PREFIXES)


def _find_new_game_window(baseline: set[int], own_hwnd: int, monitor_rect=None) -> Optional[int]:
    for hwnd in sorted(_snapshot_large_windows(min_w=960, min_h=540, monitor_rect=monitor_rect)):
        if hwnd == own_hwnd or hwnd in baseline:
            continue
        exe = _hwnd_exe_name(hwnd)
        if exe and not _ignored_exe(exe):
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
    monitor_rect=None,
) -> None:
    global _ACTIVE_STOP, _ACTIVE_THREAD
    if os.name != "nt" or stop_ev.is_set():
        return
    old_dpi = None
    try:
        user32, _, _ = _get_win32()
        try:
            old_dpi = user32.SetThreadDpiAwarenessContext(wt.HANDLE(-4))  # PER_MONITOR_AWARE_V2
        except (AttributeError, OSError):
            pass
        _run_curtain_window(bmp_bytes, title, max_wait_s, settle_s, fade_s,
                            preview_only, stop_ev, monitor_rect)
    except Exception as exc:
        log.debug("curtain worker failed: %s", type(exc).__name__)
    finally:
        if old_dpi:
            try:
                user32.SetThreadDpiAwarenessContext(old_dpi)
            except (AttributeError, OSError):
                pass
        with _LOCK:
            if _ACTIVE_STOP is stop_ev:
                _ACTIVE_STOP = None
                _ACTIVE_THREAD = None


def _run_curtain_window(
    bmp_bytes: Optional[bytes],
    title: str,
    max_wait_s: float,
    settle_s: float,
    fade_s: float,
    preview_only: bool,
    stop_ev: threading.Event,
    monitor_rect=None,
) -> None:
    if os.name != "nt" or stop_ev.is_set():
        return
    try:
        user32, _gdi32, kernel32 = _get_win32()
        with _LOCK:
            if not _ensure_wnd_class():
                return
    except Exception as exc:
        log.debug("launch curtain init failed: %s", type(exc).__name__)
        return

    parsed_bmp = parse_bmp24(bmp_bytes) if bmp_bytes else None
    bounds = _resolve_monitor_rect(user32, monitor_rect)
    mon_x, mon_y, mon_w, mon_h = bounds
    baseline = set() if preview_only else _snapshot_large_windows(monitor_rect=bounds)

    hinst = kernel32.GetModuleHandleW(None)
    ex_style = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
    style = 0x80000000  # WS_POPUP
    hwnd = user32.CreateWindowExW(
        ex_style, _CLASS_NAME, "", style, mon_x, mon_y, mon_w, mon_h, None, None, hinst, None
    )
    if not hwnd:
        return
    with _PAINT_LOCK:
        _PAINT_STATE[int(hwnd)] = (parsed_bmp, title, mon_w, mon_h)
    try:
        cache = _create_frame_cache(user32, _gdi32, hwnd, parsed_bmp, title, mon_w, mon_h)
        if cache:
            with _PAINT_LOCK:
                _PAINT_CACHE[int(hwnd)] = cache
        user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)  # LWA_ALPHA
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.UpdateWindow(hwnd)

        def _pump():
            msg = wt.MSG()
            while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

        # Reduced-motion requests shorten both edges of the transition.
        fade_in_s = min(0.28, fade_s)
        a = 0
        t_in = time.monotonic()
        while not stop_ev.is_set():
            el = time.monotonic() - t_in
            a = int(round(255.0 * _ease_out_cubic(el / fade_in_s)))
            user32.SetLayeredWindowAttributes(hwnd, 0, a, 2)
            _pump()
            if el >= fade_in_s:
                break
            time.sleep(0.014)

        # Hold until new game window appears & settles, or max_wait_s expires
        t_hold = time.monotonic()
        game_seen_at: Optional[float] = None
        game_hwnd = None
        while not stop_ev.is_set():
            _pump()
            now_m = time.monotonic()
            if preview_only:
                if (now_m - t_hold) >= max_wait_s:
                    break
            else:
                if (now_m - t_hold) >= max_wait_s:
                    break
                if (now_m - t_hold) >= 0.8:
                    candidate = _find_new_game_window(baseline, int(hwnd), bounds)
                    if candidate != game_hwnd:
                        game_hwnd = candidate
                        game_seen_at = now_m if candidate is not None else None
                    if game_seen_at is not None and (now_m - game_seen_at) >= settle_s:
                        break
            time.sleep(0.05)

        # A cancellation during fade-in must continue from the visible opacity.
        if a == 0:
            return
        start_alpha = a
        t_out = time.monotonic()
        dur = max(0.15, float(fade_s))
        while True:
            el = time.monotonic() - t_out
            frac = 1.0 - _ease_in_out_cubic(el / dur)
            user32.SetLayeredWindowAttributes(hwnd, 0, int(round(start_alpha * frac)), 2)
            _pump()
            if el >= dur:
                break
            time.sleep(0.014)
    finally:
        with _PAINT_LOCK:
            _PAINT_STATE.pop(int(hwnd), None)
            cache = _PAINT_CACHE.pop(int(hwnd), None)
        try:
            _delete_frame_cache(_gdi32, cache)
        finally:
            try:
                user32.DestroyWindow(hwnd)
            except Exception:
                pass


_GENERATION = 0


def dismiss() -> None:
    global _ACTIVE_STOP, _ACTIVE_THREAD, _GENERATION
    with _LOCK:
        _GENERATION += 1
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
    monitor_rect: Any = None,
) -> dict[str, Any]:
    """Start a non-blocking Win32 launch transition curtain. Pure no-op on non-Windows."""
    if os.name != "nt" or os.environ.get("CONTINUE_NO_LAUNCH_CURTAIN") == "1":
        return {"ok": True, "supported": False, "started": False}
    bmp = decode_bmp_b64(bmp_b64) if bmp_b64 else None
    clean_title = "".join(ch for ch in str(title or "") if ord(ch) >= 32).strip()[:80]
    mw = max(0.8, min(14.0, float(max_wait_s)))
    st = max(0.4, min(4.0, float(settle_s)))
    fd = max(0.2, min(1.5, float(fade_s)))
    stop_ev = threading.Event()
    th = threading.Thread(
        target=_run_curtain_win32,
        args=(bmp, clean_title, mw, st, fd, bool(preview_only), stop_ev),
        kwargs={"monitor_rect": validate_monitor_rect(monitor_rect)},
        name="continue-launch-curtain",
        daemon=True,
    )
    with _LOCK:
        global _ACTIVE_STOP, _ACTIVE_THREAD, _GENERATION
        _GENERATION += 1
        generation = _GENERATION
        if _ACTIVE_STOP is not None:
            _ACTIVE_STOP.set()
        _ACTIVE_STOP = stop_ev
        _ACTIVE_THREAD = th
    # A delayed start from an older generation must remain cancelled.
    with _LOCK:
        if generation != _GENERATION:
            stop_ev.set()
    th.start()
    return {"ok": True, "supported": True, "started": True, "has_frame": bmp is not None}
