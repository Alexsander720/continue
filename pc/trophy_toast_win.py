"""Pure-stdlib Windows click-through topmost in-game trophy toast overlay.

Renders a Steam-style dark-glass achievement notification in the bottom-right
corner of the primary monitor work area using Win32 user32/gdi32 via ctypes
(zero third-party libraries, works even on Windows embedded Python without
tkinter).

Design guarantees:
  - Uses WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT
    | WS_EX_LAYERED so it NEVER steals keyboard/gamepad/mouse focus from games
    and never blocks clicks underneath.
  - Smooth alpha fade-in, hold, and fade-out; self-terminates cleanly within
    max ~7 seconds (hard wall-clock cap).
  - Strictly plain text rendering via GDI DrawTextW (no HTML/script execution).
  - Never raises on headless/non-Windows environments (returns False cleanly).
"""
from __future__ import annotations

import math
import os
import re
import sys
import threading
import time
from typing import Optional

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_TOAST_LOCK = threading.Lock()

# RGB accent colors (stored as Win32 COLORREF 0x00BBGGRR)
_GRADE_COLORREF = {
    "platinum": 0x00FFD8B6,  # #b6d8ff
    "gold": 0x007AD2FF,      # #ffd27a
    "silver": 0x00E8DDD5,    # #d5dde8
    "bronze": 0x006C9AD9,    # #d99a6c
    "achievement": 0x009ED18F,  # #8fd19e
}


def _clean(text: object, limit: int) -> str:
    if not isinstance(text, str):
        return ""
    return _CTRL_RE.sub("", text).strip()[:limit]


def _colorref_for_grade(grade: str) -> int:
    return _GRADE_COLORREF.get(str(grade or "").strip().lower(), _GRADE_COLORREF["achievement"])


_GRADE_I18N = {
    "en": {"platinum": "PLATINUM", "gold": "GOLD", "silver": "SILVER", "bronze": "BRONZE"},
    "ru": {"platinum": "ПЛАТИНА", "gold": "ЗОЛОТО", "silver": "СЕРЕБРО", "bronze": "БРОНЗА"},
    "uk": {"platinum": "ПЛАТИНА", "gold": "ЗОЛОТО", "silver": "СРІБЛО", "bronze": "БРОНЗА"},
    "de": {"platinum": "PLATIN", "gold": "GOLD", "silver": "SILBER", "bronze": "BRONZE"},
    "es": {"platinum": "PLATINO", "gold": "ORO", "silver": "PLATA", "bronze": "BRONCE"},
    "pt-br": {"platinum": "PLATINA", "gold": "OURO", "silver": "PRATA", "bronze": "BRONZE"},
    "zh-cn": {"platinum": "白金", "gold": "黄金", "silver": "白银", "bronze": "青铜"},
}


def _grade_badge(grade: str, language: Optional[str] = None) -> str:
    g = str(grade or "").strip().lower()
    lg = (language or os.environ.get("CONTINUE_LANG") or "en").strip().lower().replace("_", "-")
    table = _GRADE_I18N.get(lg) or _GRADE_I18N.get(lg.split("-", 1)[0]) or _GRADE_I18N["en"]
    return table.get(g, "")


def show_windows_toast(
    title: str,
    subtitle: str = "",
    *,
    header: str = "Trophy Unlocked",
    grade: str = "achievement",
    grade_label: Optional[str] = None,
    language: Optional[str] = None,
    duration_sec: float = 4.2,
    blocking: bool = False,
) -> bool:
    """Display a non-focus-stealing Win32 topmost toast overlay on Windows.

    Returns True if launched (or displayed when blocking=True), False otherwise.
    """
    if sys.platform != "win32" or os.environ.get("CONTINUE_NO_WIN_TOAST") == "1":
        return False
    clean_title = _clean(title, 80)
    if not clean_title:
        return False
    clean_sub = _clean(subtitle, 120)
    clean_hdr = _clean(header, 48) or "Trophy Unlocked"
    accent = _colorref_for_grade(grade)
    badge = _clean(grade_label, 24) if grade_label else _grade_badge(grade, language)
    if isinstance(duration_sec, bool) or not isinstance(duration_sec, (int, float)) or not math.isfinite(duration_sec):
        hold = 4.2
    else:
        hold = max(0.3, min(float(duration_sec), 6.0))

    if blocking:
        return _run_win32_toast(clean_hdr, clean_title, clean_sub, accent, badge, hold)

    t = threading.Thread(
        target=_run_win32_toast,
        args=(clean_hdr, clean_title, clean_sub, accent, badge, hold),
        daemon=True,
        name="continue-win-toast",
    )
    t.start()
    return True


def _run_win32_toast(
    header: str, title: str, subtitle: str, accent_colorref: int, badge: str, hold_sec: float
) -> bool:
    import ctypes
    from ctypes import wintypes

    if not _TOAST_LOCK.acquire(timeout=8.0):
        return False
    try:
        # Use private WinDLL instances so setting argtypes for local Struct types
        # (WNDCLASSEXW / PAINTSTRUCT) never collides with other ctypes users
        # (e.g. pc/launch_curtain.py) sharing ctypes.windll.user32.
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        # Constants
        WS_POPUP = 0x80000000
        WS_EX_TOPMOST = 0x00000008
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_LAYERED = 0x00080000
        WS_EX_NOACTIVATE = 0x08000000
        SW_SHOWNOACTIVATE = 4
        LWA_ALPHA = 0x00000002
        WM_PAINT = 0x000F
        WM_ERASEBKGND = 0x0014
        WM_DESTROY = 0x0002
        DT_LEFT = 0x00000000
        DT_NOPREFIX = 0x00000800
        DT_SINGLELINE = 0x00000020
        DT_END_ELLIPSIS = 0x00008000
        DT_WORDBREAK = 0x00000010
        TRANSPARENT = 1
        SPI_GETWORKAREA = 0x0030
        PM_REMOVE = 0x0001

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HCURSOR),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HICON),
            ]

        class PAINTSTRUCT(ctypes.Structure):
            _fields_ = [
                ("hdc", wintypes.HDC),
                ("fErase", wintypes.BOOL),
                ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL),
                ("fIncUpdate", wintypes.BOOL),
                ("rgbReserved", ctypes.c_byte * 32),
            ]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.BeginPaint.restype = wintypes.HDC
        user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
        user32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT), wintypes.UINT]
        user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
        gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
        gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
        gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.COLORREF]
        gdi32.CreatePen.restype = wintypes.HPEN
        gdi32.Ellipse.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        gdi32.RoundRect.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        gdi32.Polygon.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.c_int]
        gdi32.CreateFontW.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
            wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
        ]
        gdi32.CreateFontW.restype = wintypes.HFONT
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
        gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        work = wintypes.RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(work), 0):
            right_edge, bottom_edge = work.right, work.bottom
        else:
            right_edge = user32.GetSystemMetrics(0) or 1920
            bottom_edge = user32.GetSystemMetrics(1) or 1080

        width, height = 424, 102
        margin = 22
        x = max(0, right_edge - width - margin)
        y = max(0, bottom_edge - height - margin)
        SWP_NOACTIVATE = 0x0010
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        DT_RIGHT = 0x00000002

        bg_brush = inner_disk = border_brush = accent_brush = None
        accent_pen = cup_pen = f_hdr = f_title = f_sub = None
        hwnd = None
        atom = 0
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = f"ContinueTrophyToast_{os.getpid()}_{threading.get_ident()}"
        try:
            bg_brush = gdi32.CreateSolidBrush(0x001D140E)       # dark slate #0e141d
            inner_disk = gdi32.CreateSolidBrush(0x00281E17)     # icon medallion fill
            border_brush = gdi32.CreateSolidBrush(0x00443428)   # crisp dark-glass border
            accent_brush = gdi32.CreateSolidBrush(accent_colorref)
            accent_pen = gdi32.CreatePen(0, 2, accent_colorref)
            cup_pen = gdi32.CreatePen(0, 1, accent_colorref)
            f_hdr = gdi32.CreateFontW(-11, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            f_title = gdi32.CreateFontW(-17, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            f_sub = gdi32.CreateFontW(-13, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")

            cup_pts = (wintypes.POINT * 6)(
                wintypes.POINT(32, 36),
                wintypes.POINT(54, 36),
                wintypes.POINT(51, 51),
                wintypes.POINT(45, 56),
                wintypes.POINT(41, 56),
                wintypes.POINT(35, 51),
            )

            def wnd_proc(hwnd_cb, msg, wparam, lparam):
                if msg == WM_ERASEBKGND:
                    return 1
                if msg == WM_PAINT:
                    ps = PAINTSTRUCT()
                    hdc = user32.BeginPaint(hwnd_cb, ctypes.byref(ps))
                    if hdc:
                        full = wintypes.RECT(0, 0, width, height)
                        inner = wintypes.RECT(1, 1, width - 1, height - 1)
                        bar = wintypes.RECT(0, 0, 5, height)
                        user32.FillRect(hdc, ctypes.byref(full), border_brush)
                        user32.FillRect(hdc, ctypes.byref(inner), bg_brush)
                        user32.FillRect(hdc, ctypes.byref(bar), accent_brush)

                        # Circular trophy medallion + metallic GDI trophy cup icon on the left
                        old_b = gdi32.SelectObject(hdc, inner_disk)
                        old_p = gdi32.SelectObject(hdc, accent_pen)
                        gdi32.Ellipse(hdc, 18, 25, 68, 75)
                        gdi32.SelectObject(hdc, accent_brush)
                        gdi32.SelectObject(hdc, cup_pen)
                        gdi32.Polygon(hdc, cup_pts, 6)
                        stem = wintypes.RECT(41, 56, 45, 63)
                        base = wintypes.RECT(35, 62, 51, 66)
                        user32.FillRect(hdc, ctypes.byref(stem), accent_brush)
                        user32.FillRect(hdc, ctypes.byref(base), accent_brush)
                        if old_b:
                            gdi32.SelectObject(hdc, old_b)
                        if old_p:
                            gdi32.SelectObject(hdc, old_p)

                        gdi32.SetBkMode(hdc, TRANSPARENT)
                        text_x = 82
                        old_f = gdi32.SelectObject(hdc, f_hdr)
                        gdi32.SetTextColor(hdc, accent_colorref)
                        hdr_right = (width - 92) if badge else (width - 16)
                        r_hdr = wintypes.RECT(text_x, 13, hdr_right, 29)
                        user32.DrawTextW(hdc, header.upper(), -1, ctypes.byref(r_hdr), DT_LEFT | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX)

                        if badge:
                            r_badge = wintypes.RECT(width - 90, 13, width - 14, 29)
                            user32.DrawTextW(hdc, badge, -1, ctypes.byref(r_badge), DT_RIGHT | DT_SINGLELINE | DT_NOPREFIX)

                        gdi32.SelectObject(hdc, f_title)
                        gdi32.SetTextColor(hdc, 0x00F8F4F0)
                        r_title = wintypes.RECT(text_x, 31, width - 16, 57)
                        user32.DrawTextW(hdc, title, -1, ctypes.byref(r_title), DT_LEFT | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX)

                        if subtitle:
                            gdi32.SelectObject(hdc, f_sub)
                            gdi32.SetTextColor(hdc, 0x00C2B09F)
                            r_sub = wintypes.RECT(text_x, 58, width - 16, height - 8)
                            user32.DrawTextW(hdc, subtitle, -1, ctypes.byref(r_sub), DT_LEFT | DT_WORDBREAK | DT_END_ELLIPSIS | DT_NOPREFIX)

                        if old_f:
                            gdi32.SelectObject(hdc, old_f)
                    user32.EndPaint(hwnd_cb, ctypes.byref(ps))
                    return 0
                if msg == WM_DESTROY:
                    return 0
                return user32.DefWindowProcW(hwnd_cb, msg, wparam, lparam)

            proc_cb = WNDPROC(wnd_proc)
            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = proc_cb
            wc.hInstance = hinst
            wc.lpszClassName = cls_name

            atom = user32.RegisterClassExW(ctypes.byref(wc))
            if not atom:
                return False

            ex_style = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED
            hwnd = user32.CreateWindowExW(
                ex_style, cls_name, "", WS_POPUP,
                x, y + 12, width, height, None, None, hinst, None,
            )
            if not hwnd:
                return False

            user32.SetLayeredWindowAttributes(hwnd, 0, 0, LWA_ALPHA)
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)

            msg_obj = wintypes.MSG()

            def _pump():
                while user32.PeekMessageW(ctypes.byref(msg_obj), hwnd, 0, 0, PM_REMOVE):
                    user32.TranslateMessage(ctypes.byref(msg_obj))
                    user32.DispatchMessageW(ctypes.byref(msg_obj))

            # Smooth slide-up + fade-in (~0.25s)
            for step in range(1, 11):
                dy = int(12 * (10 - step) / 10)
                user32.SetWindowPos(hwnd, None, x, y + dy, 0, 0, SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOZORDER)
                user32.SetLayeredWindowAttributes(hwnd, 0, int(242 * step / 10), LWA_ALPHA)
                _pump()
                time.sleep(0.025)

            # Hold
            end_hold = time.monotonic() + hold_sec
            while time.monotonic() < end_hold:
                _pump()
                time.sleep(0.04)

            # Smooth fade-out (~0.3s)
            for step in range(9, -1, -1):
                user32.SetLayeredWindowAttributes(hwnd, 0, int(242 * step / 10), LWA_ALPHA)
                _pump()
                time.sleep(0.03)
            return True
        finally:
            if hwnd:
                try:
                    user32.DestroyWindow(hwnd)
                except Exception:
                    pass
            if atom:
                try:
                    user32.UnregisterClassW(cls_name, hinst)
                except Exception:
                    pass
            for obj in (bg_brush, inner_disk, border_brush, accent_brush, accent_pen, cup_pen, f_hdr, f_title, f_sub):
                if obj:
                    try:
                        gdi32.DeleteObject(obj)
                    except Exception:
                        pass
    except Exception:
        return False
    finally:
        _TOAST_LOCK.release()
