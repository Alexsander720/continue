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
import re
import struct
import threading
import time
import weakref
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
    "battle.net.exe", "launcher.exe", "redlauncher.exe", "redprelauncher.exe",
    "eaapp.exe", "ubisoftgamelauncher.exe", "ubisoftgamelauncher64.exe", "uplay.exe",
    "rockstargameslauncher.exe", "socialclubhelper.exe", "2klauncher.exe",
    "launcherpatcher.exe", "launcherpatcher64.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe",
    "telegram.exe", "discord.exe", "obs64.exe", "spotify.exe", "code.exe",
    "windowsterminal.exe", "wt.exe", "notepad.exe", "steamtours.exe",
    "larianlauncher.exe", "paradoxlauncher.exe", "bethesdanetlauncher.exe",
    "hoyolauncher.exe", "hyp.exe", "capcomlauncher.exe", "eaanticheat.gameservice.exe",
    "eaanticheat.gameservicelauncher.exe", "easyanticheat_eos.exe", "beservice_x64.exe",
    "pspc_sdk_runtime.exe", "unrealcefsubprocess.exe", "crashreportclient.exe",
    "shadercompileworker.exe", "wgc.exe", "gog_galaxy_client.exe",
})
_IGNORED_PREFIXES = ("easyanticheat", "r5apex_eac", "battleye", "vanguard",
                     "eaanticheat", "crashreport", "pspc_sdk")

_LOCK = threading.Lock()
_WINDOW_LOCK = threading.Lock()
# threading retains running threads. Tracking them must not keep a discarded
# thread alive when its target never runs.
_WORKERS: weakref.WeakSet[threading.Thread] = weakref.WeakSet()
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
    user32.InvalidateRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT), wt.BOOL]
    user32.InvalidateRect.restype = wt.BOOL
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
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.IsWindow.argtypes = [wt.HWND]
    user32.IsWindow.restype = wt.BOOL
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
    gdi32.GetStockObject.argtypes = [ctypes.c_int]
    gdi32.GetStockObject.restype = wt.HGDIOBJ
    gdi32.SetDCBrushColor.argtypes = [wt.HDC, wt.COLORREF]
    gdi32.SetDCBrushColor.restype = wt.COLORREF
    gdi32.CreateFontW.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.LPCWSTR,
    ]
    gdi32.CreateFontW.restype = wt.HFONT
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.SaveDC.argtypes = [wt.HDC]
    gdi32.SaveDC.restype = ctypes.c_int
    gdi32.RestoreDC.argtypes = [wt.HDC, ctypes.c_int]
    gdi32.RestoreDC.restype = wt.BOOL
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
                except Exception as exc:
                    log.debug("curtain paint failed: %s", type(exc).__name__)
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
    """Normalize CSS hints to bounded physical pixels once, dropping the scale."""
    if not isinstance(value, dict):
        return None
    scale = value.get("devicePixelRatio", 1)
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 < scale <= 8:
        return None
    result = {}
    for key in ("x", "y", "w", "h"):
        n = value.get(key)
        if isinstance(n, bool) or not isinstance(n, (int, float)):
            return None
        if abs(n) > 131072 or not math.isfinite(n):
            return None
        pixels = round(n * scale)
        if abs(pixels) > 131072:
            return None
        result[key] = pixels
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


def validate_accent_hex(value: Any) -> Optional[str]:
    if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.lower()
    return None


def _zoom_crop(sw, sh, dw, dh, elapsed_s):
    x, y, w, h = _cover_crop(sw, sh, dw, dh)
    zoom = 1.0 + 0.03 * _ease_in_out_cubic(elapsed_s / 6.0)
    # Move opposite edges together so rounding never shifts the logo off centre.
    dx, dy = round((w - w / zoom) / 2), round((h - h / zoom) / 2)
    return x + dx, y + dy, w - 2 * dx, h - 2 * dy


def _blit_cover(gdi32, hdc, parsed_bmp, mon_w, mon_h, crop=None) -> bool:
    if parsed_bmp is None:
        return False
    try:
        bw, bh, bmi_hdr, pixels = parsed_bmp
        sx, sy, cw, ch = crop or _cover_crop(bw, bh, mon_w, mon_h)
        gdi32.SetStretchBltMode(hdc, 4)  # HALFTONE requires resetting brush origin.
        gdi32.SetBrushOrgEx(hdc, 0, 0, None)
        result = gdi32.StretchDIBits(hdc, 0, 0, mon_w, mon_h, sx, sy, cw, ch,
                                    pixels, bmi_hdr, 0, 0x00CC0020)
        return result not in (0, -1, 0xFFFFFFFF)
    except (ValueError, TypeError, OSError):
        return False


def _animate_frame(user32, gdi32, hwnd, dc, parsed_bmp, width, height, elapsed_s, rgb, previous):
    """Update the existing cache on its owner thread. Only repaint changed pixels."""
    crop = _zoom_crop(*parsed_bmp[:2], width, height, elapsed_s)
    changed = crop != previous
    if changed and not _blit_cover(gdi32, dc, parsed_bmp, width, height, crop):
        return previous
    # DC_BRUSH is owned by Windows. No per-tick GDI allocations or selections.
    pulse = .85 - .15 * math.cos(elapsed_s * math.tau / 2.4)
    color = sum(round(channel * pulse) << (8 * i) for i, channel in enumerate(rgb))
    bar = wt.RECT(0, height - 2, width, height)
    gdi32.SetDCBrushColor(dc, color)
    user32.FillRect(dc, ctypes.byref(bar), gdi32.GetStockObject(18))
    user32.InvalidateRect(hwnd, None if changed else ctypes.byref(bar), False)
    user32.UpdateWindow(hwnd)
    return crop


def _draw_frame(user32, gdi32, hdc, parsed_bmp, title, width, height):
    if _blit_cover(gdi32, hdc, parsed_bmp, width, height):
        return
    rc = wt.RECT(0, 0, width, height)
    brush = gdi32.CreateSolidBrush(0x001B140E)
    try:
        if not brush or not user32.FillRect(hdc, ctypes.byref(rc), brush):
            raise OSError("curtain background unavailable")
    finally:
        if brush:
            gdi32.DeleteObject(brush)
    if title:
        gdi32.SetBkMode(hdc, 1)
        gdi32.SetTextColor(hdc, 0x00F2ECE4)
        saved = gdi32.SaveDC(hdc)
        old = font = None
        try:
            font = gdi32.CreateFontW(-max(28, min(height // 24, width // 18)), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            if font:
                old = gdi32.SelectObject(hdc, font)
            user32.DrawTextW(hdc, title[:80], -1, ctypes.byref(rc), 0x0825)
        finally:
            try:
                try:
                    if old and old != wt.HGDIOBJ(-1).value:
                        gdi32.SelectObject(hdc, old)
                finally:
                    if saved:
                        gdi32.RestoreDC(hdc, saved)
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
                # A failed re-selection leaves the bitmap selected until DC deletion.
                gdi32.DeleteDC(dc)
            finally:
                if bitmap:
                    gdi32.DeleteObject(bitmap)


def _create_frame_cache(user32, gdi32, hwnd, parsed_bmp, title, width, height):
    """Compose while hidden; WM_PAINT only copies the latest finished frame."""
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
            if not user32.ReleaseDC(hwnd, screen):
                raise OSError("ReleaseDC failed")
        except BaseException:
            ready = False  # the caller will never receive the completed cache
            raise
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
    area = w * h / (mw * mh)
    return (w >= min(640, mw) and h >= min(360, mh) and
            (area >= 0.45 or (area >= 0.15 and w >= 960 and h >= 540)))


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
        # Unreal's splash can have the game's executable and a substantial size.
        name = ctypes.create_unicode_buffer(128)
        if user32.GetClassNameW(hwnd, name, len(name)) and name.value.lower() in {
                "splashscreenclass", "unrealsplashwindow", "splashscreenwindow", "#32770"}:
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


def _hwnd_exe_path(hwnd: int) -> str:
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
        buf = ctypes.create_unicode_buffer(32768)
        sz = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
            return ntpath.normcase(ntpath.normpath(buf.value)) if buf.value else ""
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def _hwnd_exe_name(hwnd: int) -> str:
    return ntpath.basename(_hwnd_exe_path(hwnd))


def _matches_install_dir(exe_path: str, expected_dir: str) -> bool:
    folder = ntpath.basename(ntpath.normpath(expected_dir)).lower()
    if folder in ("", ".", ".."):
        return False
    parts = ntpath.normcase(ntpath.normpath(exe_path)).split("\\")[:-1]
    return any(parts[i:i+3] == ["steamapps", "common", folder] for i in range(len(parts) - 2))


def _ignored_exe(exe: str) -> bool:
    name = ntpath.basename(exe).lower()
    return name in _IGNORED_EXES or name == "self" or name.startswith(_IGNORED_PREFIXES)


def _find_new_game_window(baseline: set[int], own_hwnd: int, monitor_rect=None,
                          expected_dir=None, elapsed_s=0.0) -> Optional[int]:
    fallback = None
    for hwnd in sorted(_snapshot_large_windows(min_w=960, min_h=540, monitor_rect=monitor_rect)):
        if hwnd == own_hwnd or hwnd in baseline:
            continue
        exe = _hwnd_exe_path(hwnd) if expected_dir else _hwnd_exe_name(hwnd)
        if not exe or _ignored_exe(exe):
            continue
        if not expected_dir or _matches_install_dir(exe, expected_dir):
            return hwnd
        if elapsed_s >= 2.5 and fallback is None:
            fallback = hwnd  # Keep looking for a stronger match even after grace.
    return fallback


def _run_curtain_win32(
    bmp_bytes: Optional[bytes],
    title: str,
    max_wait_s: float,
    settle_s: float,
    fade_s: float,
    preview_only: bool,
    stop_ev: threading.Event,
    monitor_rect=None,
    reduced_motion=False,
    expected_dir=None,
    accent_hex=None,
    clean_scene: bool = False,
) -> None:
    global _ACTIVE_STOP, _ACTIVE_THREAD
    old_dpi = None
    try:
        if os.name != "nt" or stop_ev.is_set():
            return
        user32, _, _ = _get_win32()
        try:
            old_dpi = user32.SetThreadDpiAwarenessContext(wt.HANDLE(-4))  # PER_MONITOR_AWARE_V2
            if not old_dpi:
                old_dpi = user32.SetThreadDpiAwarenessContext(wt.HANDLE(-3))  # PER_MONITOR_AWARE
        except (AttributeError, OSError):
            pass
        # An old topmost window must be gone before the next frame can appear.
        with _WINDOW_LOCK:
            if not stop_ev.is_set():
                _run_curtain_window(bmp_bytes, title, max_wait_s, settle_s, fade_s,
                                    preview_only, stop_ev, monitor_rect, reduced_motion,
                                    expected_dir, accent_hex, clean_scene)
    except Exception as exc:
        log.debug("curtain worker failed: %s", type(exc).__name__)
    finally:
        if old_dpi:
            try:
                user32.SetThreadDpiAwarenessContext(old_dpi)
            except Exception:
                pass
        with _LOCK:
            _WORKERS.discard(threading.current_thread())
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
    reduced_motion=False,
    expected_dir=None,
    accent_hex=None,
    clean_scene: bool = False,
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
    if clean_scene:
        # A raw scene can safely be cover-cropped if Steam changed monitors.
        # Never replace it with title text, even if the blit fails.
        title = ""
    elif parsed_bmp:
        # The logo and vignette are already baked into the display-sized frame.
        # If Steam moved displays in transit, a second crop could cut the logo off.
        bw, bh = parsed_bmp[:2]
        if abs(bw * mon_h - bh * mon_w) > .02 * bh * mon_w:
            parsed_bmp = None
    baseline = set() if preview_only else _snapshot_large_windows(monitor_rect=bounds)

    hinst = kernel32.GetModuleHandleW(None)
    ex_style = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
    style = 0x80000000  # WS_POPUP
    hwnd = user32.CreateWindowExW(
        ex_style, _CLASS_NAME, "", style, mon_x, mon_y, mon_w, mon_h, None, None, hinst, None
    )
    if not hwnd:
        return
    cache = None
    try:
        with _PAINT_LOCK:
            _PAINT_STATE[int(hwnd)] = (parsed_bmp, title, mon_w, mon_h)
        cache = _create_frame_cache(user32, _gdi32, hwnd, parsed_bmp, title, mon_w, mon_h)
        if cache:
            with _PAINT_LOCK:
                _PAINT_CACHE[int(hwnd)] = cache
        if stop_ev.is_set() or user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2) == 0:
            return
        # NOACTIVATE | TRANSPARENT never receives clicks or keyboard messages.
        # Sample only dismissal controls, ignoring the already-held launch click.
        first_poll = True

        def pressed(vk):
            state = user32.GetAsyncKeyState(vk)
            # Always use the down bit. After discarding pre-launch history,
            # also accept a short tap if Win32 still has its transition bit.
            return isinstance(state, int) and bool(state & (0x8000 if first_poll else 0x8001))

        held = {key for key in (1, 2, 4) if pressed(key)}
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.UpdateWindow(hwnd)

        def _pump():
            nonlocal first_poll
            msg = wt.MSG()
            # A busy queue must not starve cancellation or the safety deadline.
            for _ in range(32):
                if not user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, 1):
                    break
                if msg.message in (0x0010, 0x0012):  # WM_CLOSE / WM_QUIT
                    stop_ev.set()
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            alt, tab = pressed(18), pressed(9)
            if not user32.IsWindow(hwnd) or pressed(27) or (alt and tab):
                stop_ev.set()
            for key in (1, 2, 4):
                if not pressed(key):
                    held.discard(key)
                elif key not in held:
                    stop_ev.set()
            first_poll = False

        # Reduced-motion requests shorten both edges of the transition.
        fade_in_s = min(0.28, fade_s)
        a = 0
        t_in = time.monotonic()
        while not stop_ev.is_set():
            _pump()
            if stop_ev.is_set():
                break
            el = time.monotonic() - t_in
            a = int(round(255.0 * _ease_out_cubic(el / fade_in_s)))
            if user32.SetLayeredWindowAttributes(hwnd, 0, a, 2) == 0:
                return
            if el >= fade_in_s:
                break
            time.sleep(0.014)

        # Hold until new game window appears & settles, or max_wait_s expires
        t_hold = time.monotonic()
        # The scene cache stays untouched through the hold and alpha handoff.
        animate = bool(cache and parsed_bmp and not clean_scene and not reduced_motion)
        rgb = bytes.fromhex((validate_accent_hex(accent_hex) or "#7ec0ff")[1:])
        previous = None
        next_check = t_hold if expected_dir else t_hold + 0.8
        game_seen_at: Optional[float] = None
        game_hwnd = None
        while not stop_ev.is_set():
            _pump()
            if stop_ev.is_set():
                break
            now_m = time.monotonic()
            elapsed = now_m - t_hold
            if elapsed >= max_wait_s:
                break
            if not preview_only and now_m >= next_check:
                next_check = now_m + 0.05
                if expected_dir:
                    candidate = _find_new_game_window(baseline, int(hwnd), bounds, expected_dir, now_m - t_in)
                else:
                    candidate = _find_new_game_window(baseline, int(hwnd), bounds)
                if candidate != game_hwnd:
                    game_hwnd = candidate
                    game_seen_at = now_m if candidate is not None else None
                if game_seen_at is not None and (now_m - game_seen_at) >= settle_s:
                    break
            if animate:
                previous = _animate_frame(user32, _gdi32, hwnd, cache[0], parsed_bmp,
                                          mon_w, mon_h, elapsed, rgb, previous)
                time.sleep(max(0.0, 1 / 30 - (time.monotonic() - now_m)))
            else:
                time.sleep(0.05)

        # Explicit cancellation skips the decorative fade, including during handoff.
        if a == 0:
            return
        start_alpha = a
        t_out = time.monotonic()
        dur = max(0.15, float(fade_s))
        while not stop_ev.is_set():
            _pump()
            if stop_ev.is_set():
                break
            el = time.monotonic() - t_out
            frac = 1.0 - _ease_in_out_cubic(el / dur)
            if user32.SetLayeredWindowAttributes(hwnd, 0, int(round(start_alpha * frac)), 2) == 0:
                break
            if el >= dur:
                break
            time.sleep(0.014)
    finally:
        try:
            user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)
        except Exception:
            pass
        with _PAINT_LOCK:
            _PAINT_STATE.pop(int(hwnd), None)
            _PAINT_CACHE.pop(int(hwnd), None)
        try:
            _delete_frame_cache(_gdi32, cache)
        finally:
            try:
                user32.DestroyWindow(hwnd)
            except Exception:
                pass


_GENERATION = 0
_LAST_ORDER = 0


def _cancel_locked() -> int:
    global _ACTIVE_STOP, _ACTIVE_THREAD, _GENERATION
    _GENERATION += 1
    if _ACTIVE_STOP is not None:
        _ACTIVE_STOP.set()
    _ACTIVE_STOP = _ACTIVE_THREAD = None
    return _GENERATION


def reserve(order: Optional[int] = None) -> Optional[int]:
    """Cancel the previous frame before policy checks or expensive BMP decoding."""
    global _LAST_ORDER
    with _LOCK:
        if order is not None:
            # A tiny dismiss POST can overtake a multi-MB frame on another connection.
            now = time.time_ns() // 1000
            if type(order) is not int or not now - 10_000_000 <= order <= now + 1_000_000:
                return None
            if order <= _LAST_ORDER <= now + 1_000_000:
                return None
            _LAST_ORDER = order
        return _cancel_locked()


def dismiss(*, wait: bool = False) -> None:
    global _LAST_ORDER
    with _LOCK:
        workers = tuple(_WORKERS) if wait else ()
        if wait:  # Discard late deliveries from the disconnected Steam session.
            _LAST_ORDER = time.time_ns() // 1000
        _cancel_locked()
    for worker in workers:
        if worker is not threading.current_thread():
            worker.join()


def start_curtain(
    *,
    bmp_b64: Optional[str] = None,
    title: str = "",
    max_wait_s: float = 9.0,
    settle_s: float = 1.4,
    fade_s: float = 0.55,
    preview_only: bool = False,
    monitor_rect: Any = None,
    generation: Optional[int] = None,
    shutdown: Optional[threading.Event] = None,
    reduced_motion: bool = False,
    expected_dir: Optional[str] = None,
    accent_hex: Optional[str] = None,
    clean_scene: bool = False,
) -> dict[str, Any]:
    """Start a non-blocking Win32 launch transition curtain. Pure no-op on non-Windows."""
    if os.name != "nt" or os.environ.get("CONTINUE_NO_LAUNCH_CURTAIN") == "1":
        return {"ok": True, "supported": False, "started": False}
    if generation is None:
        generation = reserve()
    bmp = decode_bmp_b64(bmp_b64) if bmp_b64 else None
    clean_title = "".join(ch for ch in str(title or "") if ord(ch) >= 32).strip()[:80]
    mw = max(0.8, min(14.0, float(max_wait_s)))
    st = max(0.4, min(4.0, float(settle_s)))
    fd = max(0.2, min(1.5, float(fade_s)))
    stop_ev = threading.Event()
    th = threading.Thread(
        target=_run_curtain_win32,
        args=(bmp, clean_title, mw, st, fd, bool(preview_only), stop_ev),
        kwargs={"monitor_rect": validate_monitor_rect(monitor_rect),
                "clean_scene": bool(clean_scene),
                "reduced_motion": bool(reduced_motion),
                "expected_dir": expected_dir.strip() if isinstance(expected_dir, str) else None,
                "accent_hex": validate_accent_hex(accent_hex)},
        name="continue-launch-curtain",
        daemon=True,
    )
    with _LOCK:
        global _ACTIVE_STOP, _ACTIVE_THREAD
        if generation != _GENERATION or (shutdown is not None and shutdown.is_set()):
            stop_ev.set()
            return {"ok": True, "supported": True, "started": False}
        _ACTIVE_STOP = stop_ev
        _ACTIVE_THREAD = th
        # Publish before start so dismiss(wait=True) also joins workers that
        # have not entered their target yet. Both operations hold _LOCK.
        _WORKERS.add(th)
        try:
            th.start()
        except BaseException:
            _WORKERS.discard(th)
            stop_ev.set()
            _ACTIVE_STOP = _ACTIVE_THREAD = None
            raise
    return {"ok": True, "supported": True, "started": True, "has_frame": bmp is not None}
