"""Malformed stop headers exercise the real handler without a network listener."""
import io
import threading
import types

import pytest
import gamehub_bp


@pytest.mark.parametrize("xdg", ["", "relative-data/", "./data", "../data"])
def test_default_root_ignores_relative_xdg_data_home(tmp_path, monkeypatch, xdg):
    monkeypatch.setattr(gamehub_bp, "is_windows", lambda: False)
    monkeypatch.setattr(gamehub_bp.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("XDG_DATA_HOME", xdg)
    assert gamehub_bp.default_root() == tmp_path / ".local/share/continue-bp"


def test_default_root_accepts_absolute_xdg_data_home(tmp_path, monkeypatch):
    monkeypatch.setattr(gamehub_bp, "is_windows", lambda: False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "custom-data"))
    assert gamehub_bp.default_root() == tmp_path / "custom-data/continue-bp"


@pytest.mark.parametrize("values,expected", [
    ([], 403), ([""], 403), (["\u00e9"], 403), (["a" * 63], 403),
    (["a" * 64, "a" * 64], 403), (["A" * 64], 403),
    (["b" * 64], 403), (["a" * 64], 204),
])
def test_stop_rejects_nonascii_missing_duplicate_and_malformed_tokens(values, expected):
    request = ("POST /__continue_stop HTTP/1.1\r\nHost: 127.0.0.1:8793\r\n" +
               "".join("X-Continue-Token: " + value + "\r\n" for value in values) +
               "Content-Length: 0\r\n\r\n").encode("latin-1")
    class Connection:
        def __init__(self):
            self.output = bytearray()
        def settimeout(self, value):
            pass
        def makefile(self, *args, **kwargs):
            return io.BytesIO(request)
        def sendall(self, data):
            self.output.extend(data)
    conn = Connection()
    server = types.SimpleNamespace(server_port=8793, token="a" * 64, stop_event=threading.Event())
    gamehub_bp.MediaHandler(conn, ("127.0.0.1", 12345), server)
    assert bytes(conn.output).startswith(f"HTTP/1.0 {expected} ".encode())
    assert server.stop_event.is_set() == (expected == 204)
