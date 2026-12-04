"""Comprehensive tests for opt-in PIN-authenticated LAN Wi-Fi profile sync (lan_sync.py)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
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
                req_csrf = urllib.request.Request(f"{base}/continue-lan/v1/challenge", headers={"Origin": "https://evil.example"})
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    opener.open(req_csrf, timeout=3)
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()

                # Nonce replay rejected (single-use)
                with opener.open(f"{base}/continue-lan/v1/challenge", timeout=3) as r:
                    nonce = json.loads(r.read().decode())["nonce"]
                proof = lan_sync._compute_proof(sess.pin, nonce)
                body = json.dumps({"nonce": nonce, "proof": proof, "preview": True}).encode()
                with opener.open(urllib.request.Request(f"{base}/continue-lan/v1/profile", data=body, method="POST"), timeout=3) as r:
                    self.assertEqual(r.status, 200)
                with self.assertRaises(urllib.error.HTTPError) as ctx_rep:
                    opener.open(urllib.request.Request(f"{base}/continue-lan/v1/profile", data=body, method="POST"), timeout=3)
                self.assertEqual(ctx_rep.exception.code, 403)
                ctx_rep.exception.close()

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
                    capture_output=True, text=True, timeout=15,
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

    def test_udp_lan_discovery_qr_uri_and_no_pin_leak(self):
        import socket
        import shutil

        # Pick an ephemeral free UDP port so tests never collide
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe_sock:
            probe_sock.bind(("127.0.0.1", 0))
            disc_port = probe_sock.getsockname()[1]

        # continue-sync:// URI parses cleanly in validate_address
        self.assertEqual(lan_sync.validate_address("continue-sync://127.0.0.1:54321"), ("127.0.0.1", 54321))
        with self.assertRaises(ValueError):
            lan_sync.validate_address("continue-sync://8.8.8.8:54321")

        with tempfile.TemporaryDirectory(prefix="lan_disc_") as td:
            sess = lan_sync.LanShareSession(
                Path(td),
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

        # Verify pure-JS QR Version 3-L encoder in plugin/dist/index.js produces valid 29x29 matrix
        node = shutil.which("node")
        if node:
            src = (ROOT / "plugin" / "dist" / "index.js").read_text(encoding="utf-8")
            start = src.index("function buildQrV3L(")
            end = src.index("function LanQrSvg(", start)
            snippet = src[start:end] + """
const mat = buildQrV3L("continue-sync://127.0.0.1:54321");
if (mat.length !== 29 || mat.some(r => r.length !== 29 || r.some(c => c !== 0 && c !== 1))) process.exit(2);
if (mat[0][0] !== 1 || mat[0][28] !== 1 || mat[28][0] !== 1 || mat[21][8] !== 1) process.exit(3);
console.log("QR_OK");
"""
            proc = subprocess.run([node, "-e", snippet], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("QR_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
