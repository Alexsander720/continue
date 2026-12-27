"""Tests for Universal PS5-Style Seamless Launch Curtain (pc/launch_curtain.py & HTTP route)."""
from __future__ import annotations

import base64
import json
import struct
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PC_DIR = ROOT / "pc"
PLUGIN_DIR = ROOT / "plugin"
PY_MODULES = PLUGIN_DIR / "py_modules"
for _p in (str(PC_DIR), str(PLUGIN_DIR), str(PY_MODULES)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gamehub_bp  # noqa: E402
import launch_curtain  # noqa: E402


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
        bmp_b64 = base64.b64encode(_make_bmp24(32, 24)).decode("ascii")
        payload = json.dumps({"appid": 12345, "title": "Demo", "bmp_b64": bmp_b64}).encode("utf-8")

        # 1. Cross-site Origin must be rejected with 403 CSRF
        req_csrf = urllib.request.Request(
            url, data=payload, method="POST",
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


