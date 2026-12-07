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
    finally:
        ctypes.windll.user32.RegisterClassExW.argtypes = orig_argtypes

    # Also verify CONTINUE_NO_LAUNCH_CURTAIN=1 suppresses Win32 curtain cleanly
    monkeypatch.setenv("CONTINUE_NO_LAUNCH_CURTAIN", "1")
    res = launch_curtain.start_curtain(title="Suppressed", preview_only=True)
    assert res == {"ok": True, "supported": False, "started": False}

