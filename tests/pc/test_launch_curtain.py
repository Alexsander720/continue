"""Tests for Universal PS5-Style Seamless Launch Curtain (pc/launch_curtain.py & HTTP route)."""
from __future__ import annotations

import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

for _key, _value in {
    "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
    "CONTINUE_NO_WIN_TOAST": "1", "CONTINUE_NO_LAUNCH_CURTAIN": "1",
}.items():
    os.environ[_key] = _value

ROOT = Path(__file__).resolve().parents[2]
PC_DIR = ROOT / "pc"
PLUGIN_DIR = ROOT / "plugin"
PY_MODULES = PLUGIN_DIR / "py_modules"
for _p in (str(PC_DIR), str(PLUGIN_DIR), str(PY_MODULES)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gamehub_bp  # noqa: E402
import launch_curtain  # noqa: E402


def _mock_win32_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    import ctypes
    import types
    monkeypatch.setattr(launch_curtain, "os", types.SimpleNamespace(name="nt", environ=os.environ, getpid=os.getpid))
    if not hasattr(ctypes, "WINFUNCTYPE"):
        monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)


@pytest.mark.parametrize('phase', ['zero', 'fade-in', 'hold', 'fade-out'])
def test_cancellation_never_increases_opacity_and_cleans_worker(monkeypatch, phase):
    import types
    from unittest.mock import Mock
    stop = threading.Event()
    clock = [0.0]
    alphas = []
    cancelled = []
    destroyed = []
    def cancel():
        if not stop.is_set():
            cancelled.append((len(alphas) - 1, clock[0]))
            stop.set()
    def alpha(hwnd, color, value, flags):
        previous = alphas[-1] if alphas else 0
        alphas.append(value)
        if phase == 'fade-in' and 0 < value < 255:
            cancel()
        if phase == 'fade-out' and previous == 255 and value < previous:
            cancel()
    def sleep(seconds):
        clock[0] += seconds
        if phase == 'hold' and seconds == .05:
            cancel()
    user = Mock()
    user.GetSystemMetrics.return_value = 1080
    user.CreateWindowExW.return_value = 4242
    user.PeekMessageW.return_value = 0
    user.SetLayeredWindowAttributes.side_effect = alpha
    user.DestroyWindow.side_effect = destroyed.append
    if phase == 'zero':
        user.ShowWindow.side_effect = lambda *args: cancel()
    monkeypatch.setattr(launch_curtain, 'os', types.SimpleNamespace(name='nt'))
    monkeypatch.setattr(launch_curtain, 'time', types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    monkeypatch.setattr(launch_curtain, '_get_win32', lambda: (user, Mock(), Mock()))
    monkeypatch.setattr(launch_curtain, '_ensure_wnd_class', lambda: True)
    launch_curtain._run_curtain_win32(None, 'Fixture', .4, .1, .55, True, stop)
    assert cancelled
    index, at = cancelled[0]
    assert all(b <= a for a, b in zip(alphas[index:], alphas[index + 1:]))
    assert alphas[-1] == 0
    assert destroyed == [4242]
    assert 4242 not in launch_curtain._PAINT_STATE
    assert clock[0] - at < .7


def test_concurrent_curtains_cancel_every_previous_generation(monkeypatch):
    import types
    real_thread = threading.Thread
    barrier = threading.Barrier(2)
    events = []
    class Worker:
        def __init__(self, *, target, args, **kwargs):
            events.append(args[-1])
            barrier.wait(timeout=3)
        def start(self):
            pass
    launch_curtain.dismiss()
    monkeypatch.setattr(launch_curtain, 'os', types.SimpleNamespace(name='nt', environ={}))
    monkeypatch.setattr(launch_curtain.threading, 'Thread', Worker)
    callers = [real_thread(target=launch_curtain.start_curtain) for _ in range(2)]
    for th in callers:
        th.start()
    for th in callers:
        th.join(5)
        assert not th.is_alive()
    assert len(events) == 2
    assert sum(not ev.is_set() for ev in events) == 1
    launch_curtain.dismiss()
    assert all(ev.is_set() for ev in events)


def _make_bmp24(w: int = 32, h: int = 24, bgr: tuple[int, int, int] = (40, 80, 120)) -> bytes:
    stride = ((w * 3 + 3) // 4) * 4
    img_size = stride * h
    row = bytes(bgr) * w + b"\x00" * (stride - w * 3)
    pixels = row * h
    file_hdr = struct.pack("<2sIHHI", b"BM", 54 + img_size, 0, 0, 54)
    dib_hdr = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, img_size, 0, 0, 0, 0)
    return file_hdr + dib_hdr + pixels


def test_parse_bmp24_and_decode_b64_bounds() -> None:
    bmp = _make_bmp24(32, 24)
    parsed = launch_curtain.parse_bmp24(bmp)
    assert parsed is not None
    w, h, hdr, pixels = parsed
    assert (w, h) == (32, 24)
    assert len(hdr) == 40
    assert len(pixels) == 32 * 3 * 24

    b64 = base64.b64encode(bmp).decode("ascii")
    assert launch_curtain.decode_bmp_b64(b64) == bmp
    assert launch_curtain.decode_bmp_b64("data:image/bmp;base64," + b64) == bmp

    # Malformed / unsupported / truncated / tiny / oversized
    assert launch_curtain.parse_bmp24(b"not a bmp") is None
    assert launch_curtain.parse_bmp24(bmp[:-10]) is None
    assert launch_curtain.parse_bmp24(_make_bmp24(8, 8)) is None
    assert launch_curtain.decode_bmp_b64("!!!not-base64!!!") is None
    assert launch_curtain.decode_bmp_b64(None) is None


@pytest.mark.parametrize("value", [None, [], "1920x1080", {},
    {"x": True, "y": 0, "w": 1920, "h": 1080},
    {"x": float("nan"), "y": 0, "w": 1920, "h": 1080},
    {"x": 0, "y": float("inf"), "w": 1920, "h": 1080},
    {"x": 10 ** 500, "y": 0, "w": 1920, "h": 1080},
    {"x": 0, "y": 0, "w": 0, "h": 1080},
    {"x": 0, "y": 0, "w": 40000, "h": 1080}])
def test_monitor_rect_validation_rejects_untrusted_values(value):
    assert launch_curtain.validate_monitor_rect(value) is None


def test_monitor_rect_native_bounds_and_foreground_steam_override_css_hint(monkeypatch):
    from unittest.mock import Mock
    user = Mock()
    user.GetForegroundWindow.return_value = 42
    monkeypatch.setattr(launch_curtain, "_hwnd_exe_name", lambda hwnd: "steamwebhelper.exe")
    user.MonitorFromWindow.return_value = 77
    def monitor_info(handle, ptr):
        assert handle == 77
        assert ptr._obj.cbSize > 0
        ptr._obj.rcMonitor = launch_curtain.wt.RECT(-3840, -240, 0, 1920)
        return True
    user.GetMonitorInfoW.side_effect = monitor_info
    hint = {"x": -1900.4, "y": -120, "w": 1900, "h": 1000}
    assert launch_curtain.validate_monitor_rect(hint)["x"] == -1900
    assert launch_curtain._resolve_monitor_rect(user, hint) == (-3840, -240, 3840, 2160)
    user.MonitorFromWindow.assert_called_once_with(42, 2)
    user.MonitorFromRect.assert_not_called()

    # If Steam is no longer foreground, use the browser hint, then native rcMonitor.
    monkeypatch.setattr(launch_curtain, "_hwnd_exe_name", lambda hwnd: "game.exe")
    def from_rect(ptr, flags):
        assert flags == 2
        assert (ptr._obj.left, ptr._obj.right) == (-1900, 0)
        return 77
    user.MonitorFromRect.side_effect = from_rect
    assert launch_curtain._resolve_monitor_rect(user, hint) == (-3840, -240, 3840, 2160)
    user.GetMonitorInfoW.return_value = False
    user.GetMonitorInfoW.side_effect = None
    user.GetSystemMetrics.side_effect = lambda n: (1920, 1080)[n]
    assert launch_curtain._resolve_monitor_rect(user, {}) == (0, 0, 1920, 1080)


@pytest.mark.parametrize("source,target,expected", [
    ((1280, 720), (1920, 1080), (0, 0, 1280, 720)),
    ((1280, 720), (2560, 1080), (0, 90, 1280, 540)),
    ((1280, 720), (1920, 1200), (64, 0, 1152, 720)),
    ((1280, 720), (1024, 768), (160, 0, 960, 720)),
    ((1280, 720), (1080, 1920), (437, 0, 405, 720)),
])
def test_cover_crop_preserves_aspect(source, target, expected):
    crop = launch_curtain._cover_crop(*source, *target)
    assert crop == expected
    assert abs(crop[2] / crop[3] - target[0] / target[1]) < .002


def test_halftone_brush_origin_and_failed_blit_falls_back():
    from unittest.mock import Mock, call
    gdi = Mock()
    parsed = launch_curtain.parse_bmp24(_make_bmp24(1280, 720))
    gdi.StretchDIBits.return_value = 540
    assert launch_curtain._blit_cover(gdi, 99, parsed, 2560, 1080)
    assert gdi.mock_calls[:2] == [call.SetStretchBltMode(99, 4), call.SetBrushOrgEx(99, 0, 0, None)]
    assert gdi.StretchDIBits.call_args.args[:9] == (99, 0, 0, 2560, 1080, 0, 90, 1280, 540)
    for failure in (0, -1, 0xFFFFFFFF):
        gdi.StretchDIBits.return_value = failure
        assert not launch_curtain._blit_cover(gdi, 99, parsed, 1920, 1080)
    assert not launch_curtain._blit_cover(gdi, 99, None, 1920, 1080)


def test_cubic_easing_has_smooth_endpoints_and_stays_monotonic():
    assert launch_curtain._ease_out_cubic(.5) == .875
    assert launch_curtain._ease_in_out_cubic(.25) == .0625
    assert launch_curtain._ease_in_out_cubic(.75) == .9375
    for fn in (launch_curtain._ease_out_cubic, launch_curtain._ease_in_out_cubic):
        values = [fn(n / 100) for n in range(-1, 102)]
        assert values == sorted(values)
        assert values[0] == 0 and values[-1] == 1


@pytest.mark.parametrize("exe", ["Steam.EXE", "fixture\\Steam\\steamwebhelper.exe", "EasyAntiCheat_EOS.exe",
    "easyanticheat_launcher.exe", "BEService.exe", "CRASHPAD_HANDLER.EXE", "epicwebhelper.exe",
    "upc.exe", "EADesktop.exe", "r5apex_eac", "r5apex_eac.exe", "self"])
def test_helper_process_filter_is_case_and_path_safe(exe):
    assert launch_curtain._ignored_exe(exe)
    assert not launch_curtain._ignored_exe("r5apex.exe")
    assert not launch_curtain._ignored_exe("steamworld.exe")


def test_dwm_cloak_optional_and_hresult_handled(monkeypatch):
    from unittest.mock import Mock
    monkeypatch.setattr(launch_curtain, "_DWM_CHECKED", True)
    monkeypatch.setattr(launch_curtain, "_DWM_API", None)
    assert not launch_curtain._is_cloaked(100)
    def cloak(hwnd, attribute, ptr, size):
        assert (hwnd, attribute, size) == (100, 14, launch_curtain.ctypes.sizeof(launch_curtain.wt.DWORD))
        ptr._obj.value = 1
        return 0
    api = Mock(side_effect=cloak)
    monkeypatch.setattr(launch_curtain, "_DWM_API", api)
    assert launch_curtain._is_cloaked(100)
    api.side_effect = None
    api.return_value = -1
    assert not launch_curtain._is_cloaked(100)
    # Missing optional DLL is cached, rather than repeatedly loaded per window.
    monkeypatch.setattr(launch_curtain, "_DWM_CHECKED", False)
    monkeypatch.setattr(launch_curtain.ctypes, "WinDLL", Mock(side_effect=OSError), raising=False)
    assert not launch_curtain._is_cloaked(100)
    assert not launch_curtain._is_cloaked(100)
    assert launch_curtain.ctypes.WinDLL.call_count == 1


def test_window_snapshot_and_detection_skip_hidden_cloaked_small_and_other_monitor(monkeypatch):
    from unittest.mock import Mock
    _mock_win32_platform(monkeypatch)
    user = Mock()
    boxes = {1: (1920, 0, 3840, 1080), 2: (1920, 0, 3840, 1080),
             3: (1920, 0, 3840, 1080), 4: (1920, 0, 2600, 400),
             5: (0, 0, 1920, 1080), 6: (2000, 100, 3000, 700),
             7: (1920, 0, 3840, 1080), 8: (1920, 0, 3840, 1080),
             9: (1920, 0, 3840, 1080), 10: (1920, 0, 3840, 1080)}
    def enum(cb, _):
        for hwnd in boxes:
            assert cb(hwnd, 0) == 1
    def get_rect(hwnd, ptr):
        ptr._obj.left, ptr._obj.top, ptr._obj.right, ptr._obj.bottom = boxes[hwnd]
        return True
    user.EnumWindows.side_effect = enum
    user.GetWindowRect.side_effect = get_rect
    user.IsWindowVisible.side_effect = lambda hwnd: hwnd != 1
    user.IsIconic.side_effect = lambda hwnd: hwnd == 2
    monkeypatch.setattr(launch_curtain, "_get_win32", lambda: (user, None, None))
    monkeypatch.setattr(launch_curtain, "_is_cloaked", lambda hwnd: hwnd == 3)
    # Use real EnumWindows callback ABI, but no live enumeration/windows.
    bounds = (1920, 0, 1920, 1080)
    assert launch_curtain._snapshot_large_windows(monitor_rect=bounds) == {6, 7, 8, 9, 10}
    exes = {6: "easyanticheat_eos.exe", 7: "self", 8: "game.exe", 9: "", 10: "newgame.exe"}
    monkeypatch.setattr(launch_curtain, "_hwnd_exe_name", exes.get)
    assert launch_curtain._find_new_game_window({8}, 7, bounds) == 10
    rc = launch_curtain.wt.RECT(1920, 0, 2820, 1080)
    assert launch_curtain._substantial_window(rc, bounds)  # >=45% without a 960px width
    assert not launch_curtain._substantial_window(launch_curtain.wt.RECT(1910, 0, 1930, 1080), bounds)


@pytest.mark.parametrize("mode", ["timeout", "stable", "vanished", "dismiss", "failure"])
@pytest.mark.parametrize('bounds', [(-3840, -240, 3840, 2160), (-1920, 0, 1920, 1080)])
def test_worker_physical_monitor_placement_dpi_restore_and_bounded_lifetime(monkeypatch, mode, bounds):
    from unittest.mock import Mock
    import types
    _mock_win32_platform(monkeypatch)
    user, gdi, kernel = Mock(), Mock(), Mock()
    user.CreateWindowExW.return_value = 4242
    user.SetThreadDpiAwarenessContext.return_value = 123
    user.PeekMessageW.return_value = 0
    clock, alpha, checks = [0.0], [], []
    event = threading.Event()
    hint = {"x": -1280, "y": 0, "w": 1280, "h": 720}
    monkeypatch.setattr(launch_curtain, "_get_win32", lambda: (user, gdi, kernel))
    monkeypatch.setattr(launch_curtain, "_ensure_wnd_class", lambda: True)
    monkeypatch.setattr(launch_curtain, "_resolve_monitor_rect", lambda u, r: bounds if r == hint else None)
    monkeypatch.setattr(launch_curtain, "_snapshot_large_windows", lambda **kw: {88})
    def find(baseline, own, monitor):
        assert (baseline, own, monitor) == ({88}, 4242, bounds)
        checks.append(clock[0])
        if mode == "stable" or (mode == "vanished" and len(checks) <= 2):
            return 99
        return None
    monkeypatch.setattr(launch_curtain, "_find_new_game_window", find)
    def sleep(seconds):
        clock[0] += seconds
        if mode == "dismiss" and seconds == .05:
            launch_curtain.dismiss()
    monkeypatch.setattr(launch_curtain, "time", types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    user.SetLayeredWindowAttributes.side_effect = lambda h, c, a, f: alpha.append(a)
    if mode == "failure":
        user.UpdateWindow.side_effect = OSError("fixture error")
    monkeypatch.setattr(launch_curtain, "_ACTIVE_STOP", event)
    monkeypatch.setattr(launch_curtain, "_ACTIVE_THREAD", object())
    launch_curtain._run_curtain_win32(b"corrupt bmp", "Fixture", 3, .4, .55, False, event, hint)
    args = user.CreateWindowExW.call_args.args
    assert args[4:8] == bounds
    assert args[0] & 0x08000000 and args[0] & 0x20  # NOACTIVATE, click-through
    if mode != "failure":
        user.ShowWindow.assert_called_once_with(4242, 4)
        assert alpha[-1] == 0
        assert clock[0] <= 3 + .28 + .55 + .1
    if mode in ("timeout", "vanished"):
        assert clock[0] >= 3.28  # A vanished window must not complete settle.
    if mode == "stable":
        assert 1.4 < clock[0] < 2.5
    if mode == "dismiss":
        assert clock[0] < 1
    user.DestroyWindow.assert_called_once_with(4242)
    assert 4242 not in launch_curtain._PAINT_STATE
    assert launch_curtain._ACTIVE_STOP is None and launch_curtain._ACTIVE_THREAD is None
    dpi_calls = user.SetThreadDpiAwarenessContext.call_args_list
    assert dpi_calls[0].args[0].value == launch_curtain.wt.HANDLE(-4).value
    assert dpi_calls[-1].args == (123,)


def test_wm_paint_reads_locked_state_and_renders_crisp_title_on_bad_bmp(monkeypatch):
    from unittest.mock import Mock
    _mock_win32_platform(monkeypatch)
    user, gdi, kernel = Mock(), Mock(), Mock()
    user.RegisterClassExW.return_value = 1
    kernel.GetModuleHandleW.return_value = 7
    user.BeginPaint.return_value = 99
    gdi.CreateFontW.return_value = 12
    gdi.SelectObject.return_value = 11
    class State(dict):
        def get(self, key):
            assert launch_curtain._PAINT_LOCK.locked()
            return super().get(key)
    monkeypatch.setattr(launch_curtain, "_CLASS_REGISTERED", False)
    monkeypatch.setattr(launch_curtain, "_GLOBAL_WNDPROC", None)
    monkeypatch.setattr(launch_curtain, "_get_win32", lambda: (user, gdi, kernel))
    monkeypatch.setattr(launch_curtain, "_PAINT_STATE", State({42: (None, "Crisp title", 2560, 1440)}))
    assert launch_curtain._ensure_wnd_class()
    assert launch_curtain._GLOBAL_WNDPROC(42, 0x000F, 0, 0) == 0
    gdi.StretchDIBits.assert_not_called()
    user.FillRect.assert_called_once()
    assert user.DrawTextW.call_args.args[1] == "Crisp title"
    assert gdi.CreateFontW.call_args.args[0] == -60
    user.EndPaint.assert_called_once()


def test_start_curtain_non_windows_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(launch_curtain.os, "name", "posix")
    res = launch_curtain.start_curtain(title="Test Game", preview_only=True)
    assert res["ok"] is True
    assert res["supported"] is False
    assert res["started"] is False


def test_launch_curtain_http_route_csrf_disabled_and_sfw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    stop_event = threading.Event()
    srv = gamehub_bp.media_server(data_dir, 0, token="curtain-tok", stop_event=stop_event, version="0.2.0")

    class _DummyBackend:
        def __init__(self) -> None:
            self.settings = {"launch_curtain": False, "sfw_mode": True}
            self.sfw_ids = {555444}

        def is_sfw_hidden(self, appid: int) -> bool:
            return int(appid) in self.sfw_ids

        def call(self, method: str, args: list):
            if method == "get_settings":
                return dict(self.settings)
            return {}

    backend = _DummyBackend()
    srv.backend = backend
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    started_calls: list[dict] = []
    monkeypatch.setattr(
        launch_curtain,
        "start_curtain",
        lambda **kw: (started_calls.append(kw), {"ok": True, "supported": True, "started": True})[1],
    )

    try:
        url = f"http://127.0.0.1:{port}/api/launch_curtain"
        bmp_b64 = base64.b64encode(_make_bmp24(1280, 720)).decode("ascii")
        monitor = {"x": -1920, "y": 0, "w": 1920, "h": 1080}
        payload = json.dumps({"appid": 12345, "title": "Demo", "bmp_b64": bmp_b64,
                              "monitor_rect": monitor, "padding": " " * 600000}).encode("utf-8")
        assert 4 * 1024 * 1024 < len(payload) < 6 * 1024 * 1024
        assert launch_curtain.MAX_BMP_BYTES == 8 * 1024 * 1024

        # 1. Cross-site Origin must be rejected with 403 CSRF
        req_csrf = urllib.request.Request(
            url, data=b'{}', method="POST",
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc_csrf:
            urllib.request.urlopen(req_csrf, timeout=5)
        assert exc_csrf.value.code == 403
        exc_csrf.value.close()

        # 2. Disabled by default -> returns ok:True, started:False, disabled:True (never triggers curtain)
        req_off = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_off, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        assert body["ok"] is True
        assert body["started"] is False
        assert body["disabled"] is True
        assert started_calls == []

        # 3. Enable launch_curtain, SFW-hidden appid must return 404 fail-closed
        backend.settings["launch_curtain"] = True
        sfw_payload = json.dumps({"appid": 555444, "title": "Hidden", "bmp_b64": bmp_b64}).encode("utf-8")
        req_sfw = urllib.request.Request(url, data=sfw_payload, method="POST", headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as exc_sfw:
            urllib.request.urlopen(req_sfw, timeout=5)
        assert exc_sfw.value.code == 404
        exc_sfw.value.close()
        assert started_calls == []

        # 4. Normal enabled launch triggers start_curtain with bmp_b64
        req_ok = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_ok, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        assert body["ok"] is True
        assert body["started"] is True
        assert len(started_calls) == 1
        assert started_calls[0]["title"] == "Demo"
        assert started_calls[0]["bmp_b64"] == bmp_b64
        assert started_calls[0]["monitor_rect"] == monitor

        req_preview = urllib.request.Request(url, data=json.dumps({'appid':12345,
            'preview_only':True, 'fade_s':.2, 'monitor_rect':monitor}).encode(), method='POST')
        with urllib.request.urlopen(req_preview, timeout=5) as resp:
            assert json.load(resp)['started']
        assert started_calls[-1]['preview_only'] is True
        assert started_calls[-1]['max_wait_s'] == 1.4 and started_calls[-1]['fade_s'] == .2

        # Invalid geometry is discarded; it never reaches native coordinates.
        req_rect = urllib.request.Request(url, data=json.dumps({"appid": 12345,
            "monitor_rect": {"x": 0, "y": 0, "w": -1, "h": 1080}}).encode(), method="POST")
        with urllib.request.urlopen(req_rect, timeout=5) as resp:
            assert json.load(resp)["started"]
        assert started_calls[-1]["monitor_rect"] is None

        # Dismiss works even after disabling the feature, without an appid.
        from unittest.mock import Mock
        dismissed = Mock()
        monkeypatch.setattr(launch_curtain, "dismiss", dismissed)
        backend.settings["launch_curtain"] = False
        req_dismiss = urllib.request.Request(url + "/dismiss", data=b"{}", method="POST")
        with urllib.request.urlopen(req_dismiss, timeout=5) as resp:
            assert json.load(resp) == {"ok": True, "started": False, "dismissed": True}
            assert resp.headers["Cache-Control"] == "no-store"
        dismissed.assert_called_once()
        req_dismiss_bad = urllib.request.Request(url + "/dismiss", data=b"{}", method="POST",
                                                 headers={"Origin": "https://evil.example"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_dismiss_bad, timeout=5)
        assert exc.value.code == 403
        exc.value.close()
        dismissed.assert_called_once()
    finally:
        srv.shutdown()
        srv.server_close()


def test_private_windll_isolates_register_class_from_global_windll(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: launch_curtain and trophy_toast_win must never collide via ctypes.windll.user32."""
    import ctypes

    if launch_curtain.os.name != "nt":
        pytest.skip("Win32-only regression")

    # Simulate another Win32 module polluting global ctypes.windll.user32.RegisterClassExW.argtypes
    class _ForeignStruct(ctypes.Structure):
        _fields_ = [("x", ctypes.c_int)]

    orig_argtypes = ctypes.windll.user32.RegisterClassExW.argtypes
    monkeypatch.setattr(launch_curtain, "_CLASS_REGISTERED", False)
    try:
        ctypes.windll.user32.RegisterClassExW.argtypes = [ctypes.POINTER(_ForeignStruct)]
        assert launch_curtain._ensure_wnd_class() is True
        # Regression (7ade5d4e #5, #6): EnumWindows has explicit argtypes & re-entry preserves _GLOBAL_WNDPROC on 1410
        u32, _g32, _k32 = launch_curtain._get_win32()
        assert u32.EnumWindows.argtypes is not None
        first_cb = launch_curtain._GLOBAL_WNDPROC
        monkeypatch.setattr(launch_curtain, "_CLASS_REGISTERED", False)
        assert launch_curtain._ensure_wnd_class() is True
        assert launch_curtain._GLOBAL_WNDPROC is first_cb
    finally:
        ctypes.windll.user32.RegisterClassExW.argtypes = orig_argtypes

    # Also verify CONTINUE_NO_LAUNCH_CURTAIN=1 suppresses Win32 curtain cleanly
    monkeypatch.setenv("CONTINUE_NO_LAUNCH_CURTAIN", "1")
    res = launch_curtain.start_curtain(title="Suppressed", preview_only=True)
    assert res == {"ok": True, "supported": False, "started": False}


def test_parse_bmp24_synthesizes_canonical_40_byte_header_for_v5_bmp() -> None:
    """Regression (Adversarial #1a): BITMAPV5HEADER (dib_sz=124, biClrUsed>0) must produce biSize=40, biClrUsed=0."""
    w, h = 32, 24
    stride = ((w * 3 + 3) // 4) * 4
    img_size = stride * h
    pixel_off = 14 + 124
    file_hdr = struct.pack("<2sIHHI", b"BM", pixel_off + img_size, 0, 0, pixel_off)
    dib_hdr = struct.pack("<IiiHHIIiiII", 124, w, -h, 1, 24, 0, img_size, 0, 0, 256, 256) + b"\x00" * (124 - 40)
    bmp_v5 = file_hdr + dib_hdr + (b"\x11\x22\x33" * w + b"\x00" * (stride - w * 3)) * h
    parsed = launch_curtain.parse_bmp24(bmp_v5)
    assert parsed is not None
    pw, ph, hdr, pixels = parsed
    assert (pw, ph) == (32, 24)
    assert len(hdr) == 40
    bi_size, bi_w, bi_h, planes, bpp, comp, size_img, _x, _y, clr_used, clr_imp = struct.unpack("<IiiHHIIiiII", hdr)
    assert bi_size == 40
    assert (bi_w, bi_h, planes, bpp, comp, size_img, clr_used, clr_imp) == (32, -24, 1, 24, 0, img_size, 0, 0)
    assert len(pixels) == img_size


def test_launch_curtain_http_preview_cannot_bypass_optin_or_sfw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (Adversarial #1b): preview=True on POST /api/launch_curtain must NOT bypass appid/SFW/opt-in checks."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    stop_event = threading.Event()
    srv = gamehub_bp.media_server(data_dir, 0, token="curtain-tok2", stop_event=stop_event, version="0.2.0")

    class _DummyBackend:
        def __init__(self) -> None:
            self.settings = {"launch_curtain": False, "sfw_mode": True}

        def is_sfw_hidden(self, appid: int) -> bool:
            return int(appid) == 555444

        def call(self, method: str, args: list):
            return dict(self.settings) if method == "get_settings" else {}

    srv.backend = _DummyBackend()
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    started: list[dict] = []
    monkeypatch.setattr(launch_curtain, "start_curtain", lambda **kw: (started.append(kw), {"ok": True, "started": True})[1])
    try:
        url = f"http://127.0.0.1:{port}/api/launch_curtain"
        # Missing appid with preview=True -> 400
        req_bad = urllib.request.Request(
            url, data=json.dumps({"preview": True, "title": "Spoof"}).encode("utf-8"),
            method="POST", headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc_bad:
            urllib.request.urlopen(req_bad, timeout=5)
        assert exc_bad.value.code == 400
        exc_bad.value.close()

        # SFW-hidden appid with preview=True -> 404
        req_sfw = urllib.request.Request(
            url, data=json.dumps({"preview": True, "appid": 555444, "title": "Hidden"}).encode("utf-8"),
            method="POST", headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc_sfw:
            urllib.request.urlopen(req_sfw, timeout=5)
        assert exc_sfw.value.code == 404
        exc_sfw.value.close()

        # Valid appid with preview=True when launch_curtain=False -> disabled, never started
        req_off = urllib.request.Request(
            url, data=json.dumps({"preview": True, "appid": 12345, "title": "Demo"}).encode("utf-8"),
            method="POST", headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_off, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        assert body["started"] is False and body["disabled"] is True
        assert started == []
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize("length,status", [(6 * 1024 * 1024 + 1, 413), (-1, 413), ("oops", 400)])
def test_http_body_cap_rejects_before_reading_or_starting(monkeypatch, length, status):
    from email.message import Message
    from unittest.mock import Mock
    handler = object.__new__(gamehub_bp.MediaHandler)
    handler.path = "/api/launch_curtain"
    handler.headers = Message()
    handler.headers["Content-Length"] = str(length)
    handler.rfile = Mock()
    handler.send_error = Mock()
    monkeypatch.setattr(gamehub_bp.MediaHandler, "_is_cross_site_post", lambda h: False)
    monkeypatch.setattr(gamehub_bp.MediaHandler, "_card_layout_request", lambda h, **kw: False)
    monkeypatch.setattr(launch_curtain, "start_curtain", Mock())
    handler.do_POST()
    handler.send_error.assert_called_once_with(status)
    handler.rfile.read.assert_not_called()
    launch_curtain.start_curtain.assert_not_called()


def _run_curtain_js(script: str) -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    source = (PC_DIR / "bp_suffix.js").read_text(encoding="utf-8")
    source = source[source.index("function _pcEncodeCanvasBmp24("):source.index("try { window.__ghPC?.unload")]
    result = subprocess.run([node, "-e", source + "\n" + script], capture_output=True, text=True,
                            encoding="utf-8", timeout=20, env=os.environ.copy())
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_js_all_launch_triggers_debounce_sfw_and_dispose():
    _run_curtain_js(r"""
const assert = require('node:assert/strict');
let now = 0, app = 12345, hidden = false, settings = {launch_curtain:false};
let pluginSettings = settings, callbacks = {}, lifetime, unregistered = 0, requests = [], captures = 0;
const Date = {now: () => now};
const DATA = 'http://127.0.0.1:8795/';
const t = () => 'Continue';
const currentAppId = () => app;
const sfwSuppressed = () => hidden;
const DFL = {appActionButtonClasses:{PlayButtonContainer:'play',Disabled:'disabled'}};
const win = {screenX:-1920,screenY:0,outerWidth:1920,outerHeight:1080};
const doc = {defaultView:win, activeElement:null,
  addEventListener: (name, fn, capture) => { assert.equal(capture,true); callbacks[name]=fn; },
  removeEventListener: (name, fn, capture) => { assert.equal(callbacks[name],fn); delete callbacks[name]; }};
let activeDoc = doc, interval;
const uiDocument = () => activeDoc;
const window = {appStore:{GetAppOverviewByAppID:()=>({display_name:'Game'})},
  SteamClient:{GameSessions:{RegisterForAppLifetimeNotifications:fn=>{lifetime=fn;return {unregister:()=>unregistered++};}}}};
const fetch = (url, args) => {requests.push({url, ...JSON.parse(args.body)});return Promise.resolve();};
const setInterval = fn => {interval=fn;return 77;};
const clearInterval = n => assert.equal(n,77);
_pcCaptureStageBmpB64 = (d, aid) => {assert.equal(d,activeDoc);assert.equal(aid,12345);captures++;return 'BMP';};
const container = {};
const btn = {ownerDocument:doc,textContent:'Play',disabled:false,getAttribute:()=>null,
  closest: sel => sel === '.play' ? container : sel === '.disabled' ? null : btn};
doc.activeElement = btn;
const dispose = patchLaunchCurtain();
const click = () => callbacks.click({target:btn});
const key = (k,extra={}) => callbacks.keydown({target:btn,key:k,...extra});
click(); lifetime({bRunning:true,unAppID:app}); key('Enter');
assert.equal(requests.length,0);assert.equal(captures,0);
pluginSettings.launch_curtain = 'true'; click(); assert.equal(requests.length,0);
pluginSettings.launch_curtain = true; hidden = true;
click(); key('Enter'); lifetime({bRunning:true,unAppID:app});
assert.equal(requests.length,0);assert.equal(captures,0);
hidden = false; click(); key('Enter'); key(' '); lifetime({bRunning:true,unAppID:app});
assert.equal(requests.length,1);assert.equal(captures,1);
assert.deepEqual(requests[0].monitor_rect,{x:-1920,y:0,w:1920,h:1080});
assert.equal(requests[0].title,'Game');assert.equal(requests[0].bmp_b64,'BMP');
now=3499; click(); assert.equal(requests.length,1);
now=3500; key('Enter'); assert.equal(requests.length,2);
now=7000; key(' ',{repeat:true}); key('Enter',{ctrlKey:true}); key('Escape');
assert.equal(requests.length,2);
btn.disabled=true; key(' '); click();assert.equal(requests.length,2);btn.disabled=false;
doc.activeElement={closest:()=>null}; key('Enter');assert.equal(requests.length,2);doc.activeElement=btn;
key(' '); assert.equal(requests.length,3);click();assert.equal(requests.length,3);
now=10500; lifetime({bRunning:false,unAppID:app}); lifetime({bRunning:true,unAppID:999});
assert.equal(requests.length,3);lifetime({bRunning:true,unAppID:app});assert.equal(requests.length,4);
now=14000; doc.defaultView.closed=true; interval(); assert.equal(Object.keys(callbacks).length,0);
// Switching documents must detach both old listeners, not leak a dead CEF document.
activeDoc={defaultView:{},addEventListener(){},removeEventListener(){}};
interval();assert.equal(Object.keys(callbacks).length,0);
dispose();assert.equal(unregistered,1);dispose();assert.equal(unregistered,1);
now=17500;lifetime({bRunning:true,unAppID:app});assert.equal(requests.length,4);
""")


def test_js_capture_crisp_bmp_vignette_logo_taint_and_correct_app():
    _run_curtain_js(r"""
const assert = require('node:assert/strict');
const btoa = s => Buffer.from(s,'binary').toString('base64');
let taintLogo=false, taintVideo=false, wrongApp=false, hideLogo=false, fallbackImage=true;
const window={};
let canvases=[], gradients=[];
const video={tagName:'VIDEO',videoWidth:1920,videoHeight:1080,readyState:1,kind:'video'};
const cleanImage={naturalWidth:1920,naturalHeight:1080,kind:'image'};
const logo={complete:true,naturalWidth:900,naturalHeight:300,kind:'logo',
  getBoundingClientRect:()=>({width:hideLogo?0:200,height:70})};
const root={getAttribute:a=>a==='data-appid'?'12345':null,
  querySelector:s=>s==='video.gh-bg'?video:s==='img.gh-logo'?logo:s==='img.gh-bg'&&fallbackImage?cleanImage:null};
for(const src of [video,cleanImage,logo])src.closest=()=>wrongApp?null:root;
const doc={defaultView:{getComputedStyle:()=>({display:'block',visibility:'visible',opacity:'1'})},
  querySelector:s=>s==='.gh-root[data-appid="12345"]'&&!wrongApp?root:null,
  createElement:()=>{
    const cv={width:0,height:0,draws:[],tainted:false};
    const gradient=()=>{const stops=[];gradients.push(stops);return {addColorStop:(...a)=>stops.push(a)};};
    const ctx={drawImage:(src,...args)=>{cv.draws.push([src,...args]);
        if((src.kind==='logo'&&taintLogo)||(src.kind==='video'&&taintVideo))cv.tainted=true;},
      getImageData:(x,y,w,h)=>{if(cv.tainted)throw Error('SecurityError');
        const data=new Uint8ClampedArray(w*h*4);data.fill(255);return {data};},
      createRadialGradient:gradient,createLinearGradient:gradient,fillRect(){}};
    cv.getContext=()=>ctx;canvases.push(cv);return cv;
  }};
let bmp=_pcCaptureStageBmpB64(doc,12345), bytes=Buffer.from(bmp,'base64');
assert.equal(bytes.toString('ascii',0,2),'BM');assert.equal(bytes.length,54+1280*720*3);
assert.equal(bytes.readInt32LE(18),1280);assert.equal(bytes.readInt32LE(22),720);
assert.equal(bytes.readUInt16LE(28),24);assert.equal(gradients.length,2);
assert.equal(canvases[0].draws.length,2);assert.equal(canvases[1].width,448);
assert.equal(canvases[0].draws[1][1],416);
taintLogo=true;canvases=[];
assert.ok(_pcCaptureStageBmpB64(doc,12345));assert.equal(canvases[0].draws.length,1);
taintLogo=false;hideLogo=true;canvases=[];
assert.ok(_pcCaptureStageBmpB64(doc,12345));assert.equal(canvases.length,1);
hideLogo=false;fallbackImage=false;video.readyState=2;canvases=[];gradients=[];
assert.ok(_pcCaptureStageBmpB64(doc,12345));
assert.equal(canvases[0].draws.length,1);assert.equal(gradients.length,0);
taintVideo=true;
assert.equal(_pcCaptureStageBmpB64(doc,12345),null);
fallbackImage=true;assert.ok(_pcCaptureStageBmpB64(doc,12345));fallbackImage=false;
taintVideo=false;wrongApp=true;
assert.equal(_pcCaptureStageBmpB64(doc,12345),null);
assert.equal(_pcCaptureStageBmpB64(doc,'bad-id'),null);
// The Desktop adapter identifies native hero/logo nodes even with no BP root.
cleanImage.src='https://steamloopback.host/assets/12345/library_hero.jpg';
logo.src='https://steamloopback.host/assets/12345/logo.png';
window.__continueDesktopPage={launchContext:()=>({doc,appid:12345,background:cleanImage,logo})};
canvases=[];assert.ok(_pcCaptureStageBmpB64(doc,12345));assert.equal(canvases[0].draws.length,2);
assert.equal(canvases[0].draws[0][0],cleanImage);
taintLogo=true;canvases=[];assert.ok(_pcCaptureStageBmpB64(doc,12345));assert.equal(canvases[0].draws.length,1);
taintLogo=false;
// Steam's route may update a frame before its native hero image does.
cleanImage.src='https://fixture.invalid/steam/apps/999/library_hero.jpg';
assert.equal(_pcCaptureStageBmpB64(doc,12345),null);
cleanImage.src='https://fixture.invalid/steam/apps/12345/library_hero.jpg';
assert.ok(_pcCaptureStageBmpB64(doc,12345));
// An encoder fixture proves BMP BGR order, bottom-up rows and row padding.
const rgba=Uint8ClampedArray.from({length:17*16*4},(_,i)=>i%251);
const encoded=_pcEncodeCanvasBmp24({width:17,height:16,getContext:()=>({getImageData:()=>({data:rgba})})});
const padded=Buffer.from(encoded,'base64'),stride=52;
assert.equal(padded.length,54+stride*16);
assert.deepEqual([...padded.subarray(54,57)],[rgba[15*17*4+2],rgba[15*17*4+1],rgba[15*17*4]]);
assert.equal(padded[54+51],0);
assert.equal(_pcEncodeCanvasBmp24({width:2000,height:16,getContext:()=>({})}),null);
""")


def test_js_capture_requires_consistent_url_and_element_art_owners():
    _run_curtain_js(r"""
const assert = require('node:assert/strict');
const window={};
_pcEncodeCanvasBmp24=()=>'BMP';
let draws=[];
const doc={baseURI:'https://steamloopback.host/',querySelector:()=>null,
  defaultView:{getComputedStyle:()=>({display:'block',visibility:'visible',opacity:'1'})},
  createElement:()=>({getContext:()=>({drawImage:src=>draws.push(src),getImageData:()=>({}),
    createRadialGradient:()=>({addColorStop(){}}),createLinearGradient:()=>({addColorStop(){}}),fillRect(){}})})};
const node=(src,attrs={},owned=false,parent=null)=>({src,currentSrc:src,complete:true,naturalWidth:640,naturalHeight:360,
  getAttribute:a=>attrs[a]??null,matches:()=>owned,closest:()=>parent,
  getBoundingClientRect:()=>({width:200,height:100})});
const root=attrs=>({getAttribute:a=>attrs[a]??null});
const check=(candidate,allowed,label)=>{
  for(const asLogo of [false,true]) {
    draws=[];
    window.__continueDesktopPage={launchContext:()=>({doc,appid:12345,
      background:asLogo?node('/assets/12345/library_hero.jpg'):candidate,logo:asLogo?candidate:null})};
    const bmp=_pcCaptureStageBmpB64(doc,12345);
    assert.equal(!!bmp,asLogo||allowed,label+' BMP');
    assert.equal(draws.includes(candidate),allowed,label+(asLogo?' logo':' background'));
  }
};
for(const form of [
  id=>`https://cdn.invalid/steam/apps/${id}/library_hero.jpg`,
  id=>`https://cdn.invalid/store_item_assets/steam/apps/${id}/hash/logo.png`,
  id=>`https://steamloopback.host/assets/${id}/library_hero.jpg`,
  id=>`https://steamloopback.host/assets/${id}/hash/logo.png`,
  id=>`http://127.0.0.1:8793/hero4k/${id}`,
  id=>`http://127.0.0.1:8793/hero4k/${id}.jpg`,
  id=>`http://127.0.0.1:8793/media/${id}/loop.webm`,
  id=>`http://127.0.0.1:8793/media/${id}_hero.jpg`,
  id=>`/art?appid=${id}`,id=>`/art?v=1&APPID=${id}`,
  id=>`/assets/%${String(id).charCodeAt(0).toString(16)}${String(id).slice(1)}/hero.jpg`,
]) {
  for(const id of [12345,999]) {
    const url=form(id);
    check(node(url),id===12345,url);
    check(node(url,{'data-appid':'12345'},true),id===12345,'owned '+url);
  }
}
for(const attr of ['data-appid','data-continue-appid']) {
  for(const id of ['12345','999','','invalid','0']) {
    check(node('data:image/png;base64,opaque',{[attr]:id},true),id==='12345',attr+' '+id);
    check(node('/assets/12345/hero.jpg',{[attr]:id}),id==='12345','native '+attr+' '+id);
    check(node('blob:https://fixture.invalid/opaque',{},true,root({[attr]:id})),id==='12345','root '+attr+' '+id);
  }
}
check(node('data:image/png;base64,opaque'),false,'unproven native');
check(node('/custom/opaque.webm',{},true),false,'unproven Continue video');
check(node('/apps/12345/hero.jpg',{},true),false,'Continue URL without owner');
check(node('/apps/12345/hero.jpg',{},true,root({})),false,'unproven root');
check(node('/custom/opaque.jpg',{'data-appid':'12345'}),true,'explicit native owner');
check(node('/custom/opaque.jpg',{'data-continue-appid':'12345'},true),true,'explicit Continue owner');
check(node('/apps/12345/hero.jpg',{'data-appid':'12345','data-continue-appid':'999'}),false,'conflicting attributes');
check(node('/apps/12345/hero.jpg',{'data-appid':'12345'},true,root({'data-appid':'999'})),false,'conflicting root');
check(node('/apps/12345/assets/999/hero.jpg',{'data-appid':'12345'}),false,'conflicting paths');
check(node('/apps/12345/hero.jpg?appid=999'),false,'conflicting query');
check(node('/art?appid=12345&appid=999'),false,'repeated query');
check(node('/art?appid=bad',{'data-appid':'12345'}),false,'invalid query');
check(node('http://[',{'data-appid':'12345'}),false,'malformed URL');
const pending=node('/assets/12345/hero.jpg');pending.currentSrc='/assets/999/hero.jpg';
check(pending,false,'loaded previous app');
const requested=node('/assets/999/hero.jpg');requested.currentSrc='/assets/12345/hero.jpg';
check(requested,false,'requested previous app');
check(node('/hero4k/12345.jpg',{'data-continue-hero-original':'/assets/999/hero.jpg'}),false,'stale original marker');
""")


@pytest.mark.parametrize('sfw,appid,legacy,allowed', [
    (False, 123, False, True), (True, 123, False, True),
    (True, 999, False, False), (True, None, False, False),
    (False, None, True, True), (True, None, True, False),
])
def test_preview_rpc_art_policy_legacy_and_monitor(monkeypatch, sfw, appid, legacy, allowed):
    """Execute the actual nested RPC method without starting the backend or Windows."""
    import ast
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import Mock
    tree = ast.parse((PC_DIR / 'gamehub_bp.py').read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == 'test_launch_curtain')
    namespace = {'asyncio': asyncio}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), 'RPC', 'exec'), namespace)
    settings = {'sfw_mode': sfw, 'launch_curtain': True}
    async def get_settings():
        return settings
    backend = SimpleNamespace(is_sfw_hidden=lambda aid: aid == 999)
    plugin = SimpleNamespace(get_settings=get_settings, _pc_backend=backend)
    start = Mock(return_value={'ok': True, 'started': True})
    monkeypatch.setattr(launch_curtain, 'start_curtain', start)
    rect = {'x': -1920, 'y': 0, 'w': 1920, 'h': 1080}
    payload = {'appid': appid, 'bmp_b64': 'FRAME', 'monitor_rect': rect, 'fade_s': .2, 'clean_scene': True}
    async def run():
        args = [] if legacy else [payload]
        await namespace['test_launch_curtain'](plugin, 'Private title', *args)
        options = start.call_args.kwargs
        assert options['title'] == ('Private title' if allowed else 'Continue?')
        assert options['bmp_b64'] == ('FRAME' if allowed and not legacy else None)
        assert options['clean_scene'] is (not legacy)
        assert options['monitor_rect'] == (None if legacy else rect)
        assert options['preview_only'] is True and options['max_wait_s'] == 1.4
        assert options['fade_s'] == (.55 if legacy else .2)
        start.reset_mock()
        settings['launch_curtain'] = False
        assert (await namespace['test_launch_curtain'](plugin, 'Private title', *args))['disabled']
        start.assert_not_called()
    asyncio.run(run())


@pytest.mark.parametrize('failure', [None, 'dc', 'bitmap', 'select', 'draw'])
def test_offscreen_cache_releases_every_resource_even_on_failure(monkeypatch, failure):
    from unittest.mock import Mock, call
    user, gdi = Mock(), Mock()
    user.GetDC.return_value = 10
    gdi.CreateCompatibleDC.return_value = 0 if failure == 'dc' else 20
    gdi.CreateCompatibleBitmap.return_value = 0 if failure == 'bitmap' else 30
    gdi.SelectObject.return_value = 0 if failure == 'select' else 40
    draw = Mock(side_effect=OSError('paint failure') if failure == 'draw' else None)
    monkeypatch.setattr(launch_curtain, '_draw_frame', draw)
    if failure == 'draw':
        with pytest.raises(OSError):
            launch_curtain._create_frame_cache(user, gdi, 1, None, 'Title', 3840, 2160)
        cache = None
    else:
        cache = launch_curtain._create_frame_cache(user, gdi, 1, None, 'Title', 3840, 2160)
    if failure is None:
        assert cache == (20, 30, 40)
        draw.assert_called_once_with(user, gdi, 20, None, 'Title', 3840, 2160)
        launch_curtain._delete_frame_cache(gdi, cache)
    else:
        assert cache is None
    user.ReleaseDC.assert_called_once_with(1, 10)
    assert gdi.DeleteDC.call_args_list == ([] if failure == 'dc' else [call(20)])
    assert gdi.DeleteObject.call_args_list == ([] if failure in ('dc', 'bitmap') else [call(30)])
    if failure in (None, 'draw'):
        assert gdi.mock_calls.index(call.SelectObject(20, 40)) < gdi.mock_calls.index(call.DeleteObject(30))


def test_repeated_wm_paint_uses_cached_blit_and_no_gdi_allocations(monkeypatch):
    from unittest.mock import Mock
    _mock_win32_platform(monkeypatch)
    user, gdi, kernel = Mock(), Mock(), Mock()
    user.BeginPaint.return_value = 50
    user.RegisterClassExW.return_value = 1
    kernel.GetModuleHandleW.return_value = 7
    monkeypatch.setattr(launch_curtain, '_CLASS_REGISTERED', False)
    monkeypatch.setattr(launch_curtain, '_GLOBAL_WNDPROC', None)
    monkeypatch.setattr(launch_curtain, '_get_win32', lambda: (user, gdi, kernel))
    monkeypatch.setattr(launch_curtain, '_PAINT_STATE', {42: (None, 'Title', 3840, 2160)})
    monkeypatch.setattr(launch_curtain, '_PAINT_CACHE', {42: (60, 70, 80)})
    assert launch_curtain._ensure_wnd_class()
    for _ in range(60):
        assert launch_curtain._GLOBAL_WNDPROC(42, 0x000F, 0, 0) == 0
    assert gdi.BitBlt.call_count == user.EndPaint.call_count == 60
    assert gdi.BitBlt.call_args.args == (50, 0, 0, 3840, 2160, 60, 0, 0, 0x00CC0020)
    gdi.StretchDIBits.assert_not_called()
    gdi.CreateSolidBrush.assert_not_called()
    gdi.CreateFontW.assert_not_called()
    gdi.CreateCompatibleBitmap.assert_not_called()


@pytest.mark.parametrize('failure', ['fill', 'text'])
def test_title_frame_deletes_brush_and_font_after_draw_failure(failure):
    from unittest.mock import Mock, call
    user, gdi = Mock(), Mock()
    gdi.CreateSolidBrush.return_value = 80
    gdi.CreateFontW.return_value = 60
    gdi.SelectObject.return_value = 70
    getattr(user, 'FillRect' if failure == 'fill' else 'DrawTextW').side_effect = OSError('draw failed')
    with pytest.raises(OSError):
        launch_curtain._draw_frame(user, gdi, 10, None, 'Title', 3840, 2160)
    assert call(80) in gdi.DeleteObject.call_args_list
    if failure == 'text':
        assert call(60) in gdi.DeleteObject.call_args_list
        assert gdi.SelectObject.call_args.args == (10, 70)


def test_reduced_motion_shortens_both_native_fades(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    _mock_win32_platform(monkeypatch)
    user = Mock()
    user.CreateWindowExW.return_value = 4242
    user.PeekMessageW.return_value = 0
    clock = [0.0]
    def sleep(seconds):
        clock[0] += seconds
    monkeypatch.setattr(launch_curtain, '_get_win32', lambda: (user, Mock(), Mock()))
    monkeypatch.setattr(launch_curtain, '_ensure_wnd_class', lambda: True)
    monkeypatch.setattr(launch_curtain, '_resolve_monitor_rect', lambda *args: (-1920, 0, 1920, 1080))
    monkeypatch.setattr(launch_curtain, 'time', SimpleNamespace(monotonic=lambda:clock[0], sleep=sleep))
    launch_curtain._run_curtain_window(None, 'Title', 1.4, .4, .2, True, threading.Event())
    assert 1.8 <= clock[0] < 1.9
    assert user.SetLayeredWindowAttributes.call_args.args[2] == 0
    assert 4242 not in launch_curtain._PAINT_CACHE


def test_negative_monitor_game_window_intersection(monkeypatch):
    from unittest.mock import Mock
    _mock_win32_platform(monkeypatch)
    user = Mock()
    bounds = (-1920, 0, 1920, 1080)
    boxes = {1: (-1920, 0, 0, 1080), 2: (0, 0, 1920, 1080), 3: (-1920, 0, 0, 1080)}
    user.EnumWindows.side_effect = lambda cb, lp: [cb(h, lp) for h in boxes]
    user.IsIconic.return_value = False
    def rect(hwnd, ptr):
        ptr._obj.left, ptr._obj.top, ptr._obj.right, ptr._obj.bottom = boxes[hwnd]
        return True
    user.GetWindowRect.side_effect = rect
    monkeypatch.setattr(launch_curtain, '_get_win32', lambda: (user, Mock(), Mock()))
    monkeypatch.setattr(launch_curtain, '_is_cloaked', lambda h: False)
    monkeypatch.setattr(launch_curtain, '_hwnd_exe_name', lambda h: 'game.exe')
    assert launch_curtain._snapshot_large_windows(monitor_rect=bounds) == {1, 3}
    assert launch_curtain._find_new_game_window({1}, 42, bounds) == 3


def test_js_desktop_shared_debounce_focus_preview_sfw_and_disposal():
    _run_curtain_js(r"""
const assert=require('node:assert/strict');
let now=0, hidden=false, requests=[], rpc=[], interval, lifetime, removed=0, captures=0;
let pluginSettings={launch_curtain:true};
const Date={now:()=>now}, DATA='/';
const sfwSuppressed=()=>hidden, t=()=> 'Continue', currentAppId=()=>99;
const DFL={appActionButtonClasses:{PlayButtonContainer:'bpPlay'}};
const makeDoc=focus=>({hidden:false,defaultView:{screenX:-1920,screenY:0,outerWidth:1920,outerHeight:1080,
  matchMedia:()=>({matches:true})},hasFocus:()=>focus,callbacks:{},
  addEventListener(k,f){this.callbacks[k]=f;}, removeEventListener(k,f){assert.equal(this.callbacks[k],f);delete this.callbacks[k];}});
const bp=makeDoc(false), desktop=makeDoc(true);
let context={doc:desktop,appid:123,action:{PlayButtonContainer:'desktopPlay',Disabled:'disabled'}};
const window={__continueDesktopPage:{launchContext:()=>context},appStore:{GetAppOverviewByAppID:()=>({display_name:'Title'})},
  SteamClient:{GameSessions:{RegisterForAppLifetimeNotifications:f=>{lifetime=f;return()=>removed++;}}}};
const uiDocument=()=>bp, setInterval=f=>(interval=f,1), clearInterval=()=>{};
const fetch=(u,r)=>(requests.push(JSON.parse(r.body)),Promise.resolve({ok:true,json:()=>Promise.resolve({ok:true})}));
const call=(...args)=>(rpc.push(args),Promise.resolve({ok:true}));
_pcCaptureStageBmpB64=(d,id)=>{assert.equal(d,desktop);assert.equal(id,123);captures++;return 'FRAME';};
const button={ownerDocument:desktop,textContent:'Continue',getAttribute:()=>null,
  closest:s=>s==='.desktopPlay'?{}:s==='.disabled'?null:button};
desktop.activeElement=button;
const stop=patchLaunchCurtain();
desktop.callbacks.click({target:button});
assert.equal(requests.length,1);assert.equal(requests[0].appid,123);assert.equal(requests[0].fade_s,.2);
assert.deepEqual(requests[0].monitor_rect,{x:-1920,y:0,w:1920,h:1080});
lifetime({bRunning:true,unAppID:123});assert.equal(requests.length,1);
now=3500;desktop.callbacks.keydown({target:button,key:'Enter'});assert.equal(requests.length,2);
now=7000;desktop.callbacks.keydown({target:button,key:' '});assert.equal(requests.length,3);
now=10500;lifetime({bRunning:true,unAppID:99});assert.equal(requests.length,3);
lifetime({bRunning:true,unAppID:123});assert.equal(requests.length,4);
_pcTestLaunchCurtain(true);assert.equal(requests[4].bmp_b64,'FRAME');
assert.equal(requests[4].preview_only,true);assert.equal(rpc.length,0);
pluginSettings.launch_curtain=false;let before=captures;_pcTestLaunchCurtain(true);
assert.equal(captures,before);assert.equal(requests.length,5);assert.equal(rpc.length,0);
pluginSettings.launch_curtain=true;
hidden=true;let count=captures;now=14000;
desktop.callbacks.click({target:button});lifetime({bRunning:true,unAppID:123});_pcTestLaunchCurtain(true);
assert.equal(captures,count);assert.equal(requests.length,5);
assert.equal(rpc[0][1],'Continue?');assert.equal(rpc[0][2].appid,null);assert.equal(rpc[0][2].bmp_b64,null);
context=null;stop.refresh();assert.equal(Object.keys(desktop.callbacks).length,0);
stop();stop();assert.equal(removed,1);assert.equal(Object.keys(bp.callbacks).length,0);
lifetime({bRunning:true,unAppID:123});interval();assert.equal(requests.length,5);
""")


