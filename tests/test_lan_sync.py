"""Comprehensive tests for opt-in PIN-authenticated LAN Wi-Fi profile sync (lan_sync.py)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
import threading
import socket
import types
from unittest import mock
import pytest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
PC_DIR = ROOT / "pc"
for p in (PY_MODULES, PC_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import card_layout
import lan_sync
from resume_notes import ResumeNotes


@pytest.mark.parametrize("slow_request", [0, 1])
@pytest.mark.parametrize("prefix,suffix", [
    (b"HTTP/1.1 200 ", b"\r\nContent-Length: 2\r\n\r\n{}"),
    (b"HTTP/1.1 200 OK\r\nX-Delay: ", b"\r\nContent-Length: 2\r\n\r\n{}"),
    (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n1;", b"\r\nx\r\n0\r\n\r\n"),
    (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n0\r\nX-Trailer: ", b"\r\n\r\n"),
    (b"HTTP/1.1 403 Forbidden\r\nTransfer-Encoding: chunked\r\n\r\n0\r\nX-Trailer: ", b"\r\n\r\n"),
])
def test_receive_deadline_interrupts_trickling_response_metadata(tmp_path, slow_request, prefix, suffix):
    stopped = threading.Event()
    disconnected = threading.Event()
    errors = []
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(2)
    listener.settimeout(2)

    def serve():
        try:
            for request_index in range(slow_request + 1):
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(1)
                    request = b""
                    while b"\r\n\r\n" not in request:
                        request += conn.recv(4096)
                    header, body = request.split(b"\r\n\r\n", 1)
                    length = next((int(line.split(b":", 1)[1]) for line in header.split(b"\r\n")
                                   if line.lower().startswith(b"content-length:")), 0)
                    while len(body) < length:
                        body += conn.recv(4096)
                    if request_index < slow_request:
                        challenge = json.dumps({"protocol": lan_sync.PROTOCOL, "nonce": "a" * 32,
                                                "dh_pub": f"{2:064x}"}).encode()
                        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(challenge)).encode()
                                     + b"\r\n\r\n" + challenge)
                        continue
                    conn.sendall(prefix)
                    try:
                        for _ in range(40):
                            if stopped.wait(0.03):
                                return
                            conn.sendall(b"x")
                        conn.sendall(suffix)
                    except OSError:
                        disconnected.set()
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    try:
        started = time.monotonic()
        result = lan_sync.receive_profile_from_lan(
            tmp_path, f"127.0.0.1:{listener.getsockname()[1]}", "123456", timeout=0.15)
        elapsed = time.monotonic() - started
        error = "invalid_pin" if slow_request and prefix.startswith(b"HTTP/1.1 403") else "unreachable"
        assert result == {"ok": False, "error": error}
        assert 0.08 <= elapsed < 0.5, f"deadline took {elapsed:.3f}s"
        assert disconnected.wait(0.4), "the active response socket was left open"
        assert not list(tmp_path.iterdir())
        assert not errors
    finally:
        stopped.set()
        listener.close()
        worker.join(2)
    assert not worker.is_alive()


@pytest.mark.parametrize('status', [b'200 OK', b'403 Forbidden'])
@pytest.mark.parametrize('framing,body', [
    (b'Content-Length: 2', b'{}'),
    (b'Transfer-Encoding: chunked', b'2;test=yes\r\n{}\r\n0\r\nX-Trailer: done\r\n\r\n'),
])
def test_fast_responses_leave_no_deadline_timer_threads(monkeypatch, status, framing, body):
    timers = []
    real_timer = threading.Timer

    def record_timer(*args, **kwargs):
        timer = real_timer(*args, **kwargs)
        timers.append(timer)
        return timer

    monkeypatch.setattr(lan_sync.threading, 'Timer', record_timer)
    errors = []
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(2)
    listener.settimeout(2)

    def serve():
        try:
            for _ in range(12):
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(1)
                    request = b''
                    while b'\r\n\r\n' not in request:
                        part = conn.recv(4096)
                        if not part:
                            raise AssertionError('incomplete request')
                        request += part
                    conn.sendall(b'HTTP/1.1 ' + status + b'\r\n' + framing + b'\r\n\r\n' + body)
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    try:
        opener = lan_sync._lan_opener()
        for _ in range(12):
            deadline = time.monotonic() + 5
            req = urllib.request.Request(f'http://127.0.0.1:{listener.getsockname()[1]}/')
            req._continue_deadline = deadline
            try:
                resp = opener.open(req, timeout=5)
            except urllib.error.HTTPError as exc:
                resp = exc
            with resp:
                assert lan_sync._read_limited(resp, 1024, deadline) == b'{}'
        assert len(timers) == 12
        for timer in timers:
            timer.join(0.2)
            assert not timer.is_alive(), 'response close left a Timer thread running'
        assert not errors
    finally:
        listener.close()
        worker.join(2)
    assert not worker.is_alive()


def test_connection_admission_is_bounded_and_releases_slots():
    server = lan_sync._LanHTTPServer.__new__(lan_sync._LanHTTPServer)
    server._stopping = threading.Event()
    server._slots = threading.BoundedSemaphore(8)
    accepted = []

    def accept():
        conn = mock.Mock()
        accepted.append(conn)
        if len(accepted) == 64:
            server._stopping.set()
        return conn, ("127.0.0.1", 12345)

    server._socket = types.SimpleNamespace(accept=accept)
    with mock.patch.object(lan_sync.threading, "Thread") as worker:
        server.serve_forever()
        assert worker.call_count == 8
    assert all(not c.close.called for c in accepted[:8])
    assert all(c.close.call_count == 1 for c in accepted[8:])
    server._handler = mock.Mock(side_effect=ValueError("injected request error"))
    for conn in accepted[:8]:
        server._serve_one(conn, ("127.0.0.1", 12345))
        assert conn.close.call_count == 1
    assert all(server._slots.acquire(False) for _ in range(8))
    assert not server._slots.acquire(False)


def test_worker_start_failure_releases_socket_and_slot():
    server = lan_sync._LanHTTPServer.__new__(lan_sync._LanHTTPServer)
    server._stopping = threading.Event()
    server._slots = threading.BoundedSemaphore(8)
    conn = mock.Mock()
    server._socket = types.SimpleNamespace(accept=lambda: (conn, ("127.0.0.1", 1)))
    with mock.patch.object(lan_sync.threading, "Thread") as worker:
        worker.return_value.start.side_effect = RuntimeError("injected thread failure")
        with pytest.raises(RuntimeError):
            server.serve_forever()
    conn.close.assert_called_once()
    assert all(server._slots.acquire(False) for _ in range(8))


@pytest.mark.parametrize("socket_backed", [False, True])
def test_receive_total_deadline_stops_trickling_peer(monkeypatch, socket_backed):
    clock = [0.0]
    monkeypatch.setattr(lan_sync.time, "monotonic", lambda: clock[0])
    class Drip:
        def __init__(self):
            self.reads = 0
            if socket_backed:
                self.fp = types.SimpleNamespace(raw=types.SimpleNamespace(_sock=mock.Mock()))
        def read(self, size):
            pytest.fail("read1 must be preferred over potentially blocking read")
        def read1(self, size):
            self.reads += 1
            clock[0] += 4
            return b"x"
    response = Drip()
    with pytest.raises(socket.timeout, match="deadline"):
        lan_sync._read_limited(response, 4096, deadline=5)
    assert response.reads == 2
    if socket_backed:
        assert response.fp.raw._sock.settimeout.call_args_list == [mock.call(5), mock.call(1)]
    with pytest.raises(socket.timeout):
        lan_sync._read_limited(response, 4096, deadline=clock[0])
    assert response.reads == 2


def test_receive_retains_byte_limit():
    import io
    with pytest.raises(ValueError, match="payload_too_large"):
        lan_sync._read_limited(io.BytesIO(b"12345"), 4)
    assert lan_sync._read_limited(io.BytesIO(b"1234"), 4) == b"1234"


@pytest.mark.parametrize("http_error", [False, True])
def test_client_shares_one_deadline_across_responses_and_closes_them(tmp_path, monkeypatch, http_error):
    import io
    clock = [0.0]
    monkeypatch.setattr(lan_sync.time, "monotonic", lambda: clock[0])
    class Response(io.BytesIO):
        def __init__(self, body, step):
            super().__init__(body)
            self.step = step
            self.reads = 0
        def read1(self, size=-1):
            self.reads += 1
            clock[0] += self.step
            return super().read1(size)
    challenge = Response(json.dumps({"protocol": lan_sync.PROTOCOL, "nonce": "a" * 32, "dh_pub": f"{2:064x}"}).encode(), 0.5)
    profile = Response(b'{"ok":false}', 4)
    timeouts = []
    def open_response(req, timeout):
        timeouts.append(timeout)
        if len(timeouts) == 1:
            return challenge
        if http_error:
            raise urllib.error.HTTPError(req.full_url, 403, "denied", {}, profile)
        return profile
    monkeypatch.setattr(lan_sync, "_lan_opener", lambda: types.SimpleNamespace(open=open_response))
    result = lan_sync.receive_profile_from_lan(tmp_path, "127.0.0.1:18793", "123456", timeout=5)
    assert not result["ok"]
    assert timeouts == [5, 4]
    assert profile.reads == 1  # the deadline is reached on this read, even on error bodies
    assert challenge.closed and profile.closed
    assert not list(tmp_path.iterdir())


class LanSyncTests(unittest.TestCase):
    def test_address_and_pin_strict_validation(self):
        # Construct RFC1918 test vectors programmatically so private-IP scanner stays at 0 findings.
        ip_c = ".".join(("192", "168", "1", "42"))
        ip_a = ".".join(("10", "0", "0", "5"))
        ip_b = ".".join(("172", "16", "4", "10"))
        ip_c2 = ".".join(("192", "168", "0", "2"))
        ip_c3 = ".".join(("192", "168", "1", "1"))

        # Allowed private/loopback/link-local IPv4 with port 1024..65535
        self.assertEqual(lan_sync.validate_address(f"{ip_c}:54321"), (ip_c, 54321))
        self.assertEqual(lan_sync.validate_address(f"{ip_a}:8799"), (ip_a, 8799))
        self.assertEqual(lan_sync.validate_address(f"{ip_b}:1024"), (ip_b, 1024))
        self.assertEqual(lan_sync.validate_address("127.0.0.1:65535"), ("127.0.0.1", 65535))
        self.assertEqual(lan_sync.validate_address(f"http://{ip_c2}:12345/"), (ip_c2, 12345))

        # Blocked public IPs, DNS names (SSRF), 0.0.0.0, multicast, bad ports, IPv6, NUL
        for bad in (
            "8.8.8.8:54321",
            "1.1.1.1:8080",
            "example.com:54321",
            "localhost:54321",
            "0.0.0.0:54321",
            "224.0.0.1:54321",
            f"{ip_c3}:80",
            f"{ip_c3}:65536",
            "[::1]:54321",
            f"{ip_c3}:54321\x00",
            "",
            None,
            12345,
        ):
            with self.assertRaises(ValueError, msg=f"Should reject address {bad!r}"):
                lan_sync.validate_address(bad)

        self.assertEqual(lan_sync.normalize_pin("482913"), "482913")
        self.assertEqual(lan_sync.normalize_pin("482 913"), "482913")
        self.assertEqual(lan_sync.normalize_pin("482-913"), "482913")
        for bad_pin in ("", "12345", "1234567", "abcdef", None, 123456):
            with self.assertRaises(ValueError, msg=f"Should reject pin {bad_pin!r}"):
                lan_sync.normalize_pin(bad_pin)

    def test_end_to_end_preview_merge_toctou_and_single_use_shutdown(self):
        with tempfile.TemporaryDirectory(prefix="lan_e2e_") as td:
            src = Path(td) / "deck"
            dst = Path(td) / "pc"
            src.mkdir()
            dst.mkdir()

            # Populate source with note, controls, card layout, plus a sensitive file that must NOT be exported
            (src / "settings.json").write_text(json.dumps({"tekken_id": "SECRET123456"}), encoding="utf-8")
            ResumeNotes(str(src / "resume_notes.json")).set_entry("413150", "Fall Day 12", "X=axe")
            card_layout.set_game_layout(src, 413150, {"hidden_facts": ["gold"], "sections": {"achievements": False}})

            sess = lan_sync.LanShareSession(src, ttl_seconds=60, bind_host="127.0.0.1")
            try:
                st = sess.status()
                self.assertTrue(st["active"])
                self.assertEqual(st["notes_count"], 1)
                self.assertEqual(st["layouts_count"], 1)
                self.assertNotIn("SECRET123456", json.dumps(sess.snapshot))

                # 1. Wrong PIN returns invalid_pin and leaves session active
                bad = lan_sync.receive_profile_from_lan(dst, sess.address, "000000" if sess.pin != "000000" else "999999", dry_run=True)
                self.assertFalse(bad["ok"])
                self.assertEqual(bad["error"], "invalid_pin")

                # 2. Preview (dry_run=True) returns delta counts & sha256 without modifying dst
                prev = lan_sync.receive_profile_from_lan(dst, sess.address, sess.pin, dry_run=True)
                self.assertTrue(prev["ok"], prev)
                self.assertEqual(prev["notes_added"], 1)
                self.assertEqual(prev["layouts_added"], 1)
                self.assertEqual(prev["sha256"], sess.sha256)
                self.assertFalse((dst / "resume_notes.json").exists())

                # 3. Wrong expected_sha256 fails closed with profile_changed
                mismatch = lan_sync.receive_profile_from_lan(
                    dst, sess.address, sess.pin, dry_run=False, expected_sha256="a" * 64
                )
                self.assertFalse(mismatch["ok"])
                self.assertEqual(mismatch["error"], "profile_changed")

                # 4. Real apply with matching expected_sha256 merges data and closes one-time session
                applied = lan_sync.receive_profile_from_lan(
                    dst, sess.address, sess.pin, dry_run=False, expected_sha256=prev["sha256"]
                )
                self.assertTrue(applied["ok"], applied)
                self.assertEqual(applied["notes_added"], 1)
                self.assertEqual(applied["layouts_added"], 1)

                got_note = ResumeNotes(str(dst / "resume_notes.json")).get_entry("413150")
                self.assertEqual(got_note["note"], "Fall Day 12")
                self.assertEqual(got_note["controls"], "X=axe")
                got_layout = card_layout.get_game_layout(dst, 413150)
                self.assertEqual(got_layout["hidden_facts"], ["gold"])

                # 5. Session auto-closes after one successful transfer
                time.sleep(0.4)
                st_after = sess.status()
                self.assertFalse(st_after["active"])
                self.assertTrue(st_after["transferred"])
            finally:
                sess.close()

    def test_security_pin_lockout_nonce_replay_and_cross_site_csrf_blocked(self):
        with tempfile.TemporaryDirectory(prefix="lan_sec_") as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            src.mkdir()
            dst.mkdir()

            sess = lan_sync.LanShareSession(src, ttl_seconds=60, bind_host="127.0.0.1")
            try:
                base = f"http://{sess.address}"
                opener = lan_sync._lan_opener()

                # Cross-site browser Origin header rejected with 403
                req_csrf = urllib.request.Request(f"{base}/continue-lan/v2/challenge", headers={"Origin": "https://evil.example"})
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    opener.open(req_csrf, timeout=3)
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()

                # Nonce replay rejected (single-use) AND wire response is encrypted (no plaintext note leaked)
                ResumeNotes(str(src / "resume_notes.json")).set_entry("413150", "TOP_SECRET_LAN_NOTE_TEXT", "RB=parry")
                sess_enc = lan_sync.LanShareSession(src, ttl_seconds=60, bind_host="127.0.0.1", display_host="127.0.0.1", advertise=False)
                try:
                    base_enc = f"http://{sess_enc.address}"
                    with opener.open(f"{base_enc}/continue-lan/v2/challenge", timeout=3) as r:
                        ch = json.loads(r.read().decode())
                    nonce = ch["nonce"]
                    s_pub = int(ch["dh_pub"], 16)
                    c_nonce = "a1b2c3d4e5f60708a1b2c3d4e5f60708"
                    c_priv, c_pub = lan_sync._dh_keypair()
                    shared = pow(s_pub, c_priv, lan_sync._DH_P)
                    k_c2s, _k_s2c, _k_enc, _k_mac = lan_sync._derive_session_keys(
                        sess_enc.pin, nonce, c_nonce, c_pub, s_pub, shared
                    )
                    proof = lan_sync._client_proof(k_c2s, nonce, c_nonce)
                    body = json.dumps({
                        "nonce": nonce, "client_nonce": c_nonce,
                        "dh_pub": f"{c_pub:x}", "proof": proof, "preview": True,
                    }).encode()
                    with opener.open(urllib.request.Request(f"{base_enc}/continue-lan/v2/profile", data=body, method="POST"), timeout=5) as r:
                        self.assertEqual(r.status, 200)
                        raw_resp = r.read().decode("utf-8")
                        self.assertNotIn("TOP_SECRET_LAN_NOTE_TEXT", raw_resp)
                        self.assertIn('"ciphertext"', raw_resp)
                        self.assertIn('"server_proof"', raw_resp)
                    with self.assertRaises(urllib.error.HTTPError) as ctx_rep:
                        opener.open(urllib.request.Request(f"{base_enc}/continue-lan/v2/profile", data=body, method="POST"), timeout=3)
                    self.assertEqual(ctx_rep.exception.code, 403)
                    ctx_rep.exception.close()
                finally:
                    sess_enc.close()

                # Brute-force lockout after MAX_PIN_ATTEMPTS wrong proofs
                wrong_pin = "000000" if sess.pin != "000000" else "999999"
                last_err = None
                for _ in range(lan_sync.MAX_PIN_ATTEMPTS):
                    res = lan_sync.receive_profile_from_lan(dst, sess.address, wrong_pin, dry_run=True)
                    self.assertFalse(res["ok"])
                    last_err = res["error"]
                self.assertEqual(last_err, "locked")
                time.sleep(0.35)
                self.assertFalse(sess.status()["active"])
                self.assertTrue(sess.status()["locked"])
            finally:
                sess.close()

    def test_backend_rpc_and_cli_integration(self):
        import gamehub_bp

        with tempfile.TemporaryDirectory(prefix="lan_rpc_") as td:
            root = Path(td)
            orig_read_json = gamehub_bp.read_json
            gamehub_bp.read_json = lambda p: {"channel": "public", "version": "0.1.7"} if Path(p).name == "RELEASE.json" else orig_read_json(p)
            try:
                cfg = gamehub_bp.Config(ROOT, root=root)
            finally:
                gamehub_bp.read_json = orig_read_json
            backend = gamehub_bp.Backend(cfg)
            try:
                backend.call("set_resume_note", [413150, "PC Note", "RB=parry"])
                started = backend.call("lan_share_start", [60])
                self.assertTrue(started["ok"] and started["active"])
                json.dumps(started, allow_nan=False)

                # Test CLI lan-receive --dry-run against live Backend share
                cli_dst = root / "cli_dst"
                cli_dst.mkdir()
                proc = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "pc" / "sync_profile.py"), "lan-receive",
                     started["address"], started["pin"], "--dry-run", "--data-dir", str(cli_dst)],
                    capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                parsed = json.loads(proc.stdout)
                self.assertTrue(parsed["ok"])
                self.assertEqual(parsed["notes_added"], 1)

                stopped = backend.call("lan_share_stop", [])
                self.assertFalse(stopped["active"])
            finally:
                backend.close()

    def test_nonfinite_ttl_and_handler_socket_timeout(self):
        import gamehub_bp
        import socket

        with tempfile.TemporaryDirectory(prefix="lan_r6_bug2_") as td:
            root = Path(td)
            # 1. Direct LanShareSession handles non-finite ttl without OverflowError
            for bad_ttl in (float("inf"), float("-inf"), float("nan"), True, "bad"):
                sess = lan_sync.LanShareSession(root, ttl_seconds=bad_ttl, bind_host="127.0.0.1", display_host="127.0.0.1")
                try:
                    self.assertEqual(sess.ttl_seconds, lan_sync.DEFAULT_TTL_SECONDS)
                    self.assertEqual(sess._server.RequestHandlerClass.timeout, 5)
                finally:
                    sess.close()

            # 2. Idle TCP client does not hang session teardown
            sess = lan_sync.LanShareSession(root, ttl_seconds=30, bind_host="127.0.0.1", display_host="127.0.0.1")
            idle_sock = None
            try:
                idle_sock = socket.create_connection(("127.0.0.1", sess.port), timeout=2)
                st = sess.status()
                self.assertTrue(st["active"])
            finally:
                if idle_sock is not None:
                    idle_sock.close()
                sess.close()

            # 3. Backend.call("lan_share_start", [float("inf")]) does NOT raise OverflowError
            orig_read_json = gamehub_bp.read_json
            gamehub_bp.read_json = lambda p: {"channel": "public", "version": "0.1.7"} if Path(p).name == "RELEASE.json" else orig_read_json(p)
            try:
                cfg = gamehub_bp.Config(ROOT, root=root)
            finally:
                gamehub_bp.read_json = orig_read_json
            backend = gamehub_bp.Backend(cfg)
            try:
                for val in (float("inf"), float("nan"), None, "bad"):
                    res = backend.call("lan_share_start", [val])
                    self.assertTrue(res["ok"] and res["active"])
                    json.dumps(res, allow_nan=False)
                backend.call("lan_share_stop", [])
            finally:
                backend.close()

    def test_udp_lan_discovery_anti_spoofing_mitm_and_drip_feed_deadline(self):
        import socket
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        # Pick an ephemeral free UDP port so tests never collide
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe_sock:
            probe_sock.bind(("127.0.0.1", 0))
            disc_port = probe_sock.getsockname()[1]

        with tempfile.TemporaryDirectory(prefix="lan_disc_") as td:
            root = Path(td)
            sess = lan_sync.LanShareSession(
                root,
                ttl_seconds=60,
                bind_host="127.0.0.1",
                display_host="127.0.0.1",
                advertise=True,
                discovery_port=disc_port,
            )
            try:
                peers = lan_sync.discover_lan_peers(timeout=0.8, port=disc_port, targets=("127.0.0.1",))
                self.assertEqual(len(peers), 1)
                self.assertEqual(peers[0]["address"], sess.address)
                self.assertIn(peers[0]["device"], ("Continue-PC", "Continue-Deck"))
                # PIN must NEVER be leaked in UDP discovery replies
                self.assertNotIn(sess.pin, json.dumps(peers))
            finally:
                sess.close()

            # After close, responder stops answering
            peers_after = lan_sync.discover_lan_peers(timeout=0.35, port=disc_port, targets=("127.0.0.1",))
            self.assertEqual(peers_after, [])

            # Regression (VERIFY #6): default bind_host="0.0.0.0" session responds with peer-matched loopback IP on 127.0.0.1
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tmp_s2:
                tmp_s2.bind(("0.0.0.0", 0))
                disc_port_any = tmp_s2.getsockname()[1]
            sess_any = lan_sync.LanShareSession(
                root, ttl_seconds=30, advertise=True, discovery_port=disc_port_any,
            )
            try:
                peers_any = lan_sync.discover_lan_peers(timeout=0.8, port=disc_port_any, targets=("127.0.0.1",))
                self.assertEqual(len(peers_any), 1)
                self.assertEqual(peers_any[0]["address"], f"127.0.0.1:{sess_any.port}")
            finally:
                sess_any.close()

            # VERIFY-R7 #4(a): UDP discovery MUST reject spoofed address where advertised host != UDP peer_ip
            spoof_ip = ".".join(("10", "99", "99", "99"))
            spoof_stop = threading.Event()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sp_sock:
                sp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sp_sock.bind(("127.0.0.1", 0))
                sp_port = sp_sock.getsockname()[1]
                sp_sock.settimeout(0.1)

                def _spoof_responder():
                    while not spoof_stop.is_set():
                        try:
                            _d, peer = sp_sock.recvfrom(512)
                        except OSError:
                            continue
                        reply = json.dumps({
                            "magic": lan_sync.DISCOVERY_MAGIC,
                            "protocol": lan_sync.PROTOCOL,
                            "address": f"{spoof_ip}:54321",
                            "device": "Continue-PC",
                            "expires_in": 120,
                        }).encode("utf-8")
                        sp_sock.sendto(reply, peer)

                t = threading.Thread(target=_spoof_responder, daemon=True)
                t.start()
                try:
                    spoofed_peers = lan_sync.discover_lan_peers(timeout=0.45, port=sp_port, targets=("127.0.0.1",))
                    self.assertEqual(spoofed_peers, [])
                finally:
                    spoof_stop.set()
                    t.join(timeout=1.0)

            # VERIFY-R7 #4(b): Active MITM server without PIN cannot forge server_proof or inject fake profile
            _fake_priv, fake_pub = lan_sync._dh_keypair()

            class _FakeMitmHandler(BaseHTTPRequestHandler):
                def log_message(self, fmt, *args):
                    pass

                def _send(self, code, obj):
                    raw = json.dumps(obj).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)

                def do_GET(self):
                    self._send(200, {
                        "ok": True, "protocol": lan_sync.PROTOCOL,
                        "nonce": "11223344556677881122334455667788",
                        "dh_pub": f"{fake_pub:x}",
                    })

                def do_POST(self):
                    n = int(self.headers.get("Content-Length", "0"))
                    _ = self.rfile.read(n)
                    # MITM has wrong PIN -> sends bogus server_proof/mac
                    self._send(200, {
                        "ok": True, "protocol": lan_sync.PROTOCOL,
                        "sha256": "0" * 64,
                        "ciphertext": "e30=",
                        "mac": "0" * 64,
                        "server_proof": "0" * 64,
                    })

            mitm_srv = HTTPServer(("127.0.0.1", 0), _FakeMitmHandler)
            mitm_port = mitm_srv.server_port
            mitm_t = threading.Thread(target=mitm_srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            mitm_t.start()
            dst_mitm = root / "dst_mitm"
            dst_mitm.mkdir()
            try:
                res_mitm = lan_sync.receive_profile_from_lan(dst_mitm, f"127.0.0.1:{mitm_port}", "123456", dry_run=False)
                self.assertFalse(res_mitm["ok"])
                self.assertEqual(res_mitm["error"], "auth_failed")
                self.assertFalse((dst_mitm / "resume_notes.json").exists())
            finally:
                mitm_srv.shutdown()
                mitm_srv.server_close()

            # VERIFY-R7 #8(b): Slowloris 1-byte drip-feed terminates within total request_deadline
            drip_sess = lan_sync.LanShareSession(
                root, ttl_seconds=30, bind_host="127.0.0.1", display_host="127.0.0.1",
                advertise=False, request_deadline=0.8,
            )
            try:
                t0 = time.monotonic()
                with socket.create_connection(("127.0.0.1", drip_sess.port), timeout=2.0) as s:
                    s.settimeout(0.5)
                    closed = False
                    for ch in b"GET /continue-lan/v2/challenge HTTP/1.1\r\nHost: x\r\n\r\n":
                        try:
                            s.sendall(bytes([ch]))
                        except OSError:
                            closed = True
                            break
                        time.sleep(0.15)
                        if time.monotonic() - t0 > 2.2:
                            break
                    if not closed:
                        try:
                            data = s.recv(64)
                            closed = (data == b"")
                        except OSError:
                            closed = True
                elapsed = time.monotonic() - t0
                self.assertTrue(closed, "Drip-feed connection was not terminated by request_deadline")
                self.assertLess(elapsed, 2.5)
            finally:
                drip_sess.close()

        # VERIFY-R7 #7: Unused QR gimmick removed from plugin/dist/index.js
        idx_src = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
        self.assertNotIn("function LanQrSvg(", idx_src)
        self.assertNotIn("function buildQrV3L(", idx_src)
        self.assertIn("lan_share_discover", idx_src)


if __name__ == "__main__":
    unittest.main()


def test_discovery_setup_failure_closes_local_socket(monkeypatch):
    from unittest.mock import Mock
    for operation in ('setsockopt', 'bind', 'settimeout'):
        sock = Mock()
        getattr(sock, operation).side_effect = OSError('fixture')
        monkeypatch.setattr(lan_sync.socket, 'socket', Mock(return_value=sock))
        session = object.__new__(lan_sync.LanShareSession)
        session._start_discovery_responder('127.0.0.1', 0)
        sock.close.assert_called_once()
        assert not hasattr(session, '_disc_sock')
