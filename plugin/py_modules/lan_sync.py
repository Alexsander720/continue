"""Opt-in local Wi-Fi (LAN) profile sync for Continue? (PC <-> Steam Deck).

Zero cloud servers, zero accounts, zero background ports until the user explicitly
starts a temporary sharing session (default TTL: 180s, single-use transfer, max 5
PIN attempts).

Protocol `continue-lan-v2` (pure Python stdlib):
  - Ephemeral 2048-bit MODP Group 14 Diffie-Hellman (RFC 3526) + PBKDF2-HMAC-SHA256
    (100,000 iterations) keyed by the 6-digit PIN and both nonces.
  - Mutual authentication: server verifies client proof (5-attempt lockout) and
    client verifies server proof + Encrypt-then-MAC tag BEFORE decrypting or
    accepting any profile.
  - Wire confidentiality: profile JSON is encrypted with a SHA-256 CTR stream
    keyed by the DH+PIN master secret so passive Wi-Fi sniffers cannot read
    profile data or offline-crack the PIN.
  - Active MITM threat model note: against an active on-LAN attacker who intercepts
    the HTTP exchange, PBKDF2-HMAC-SHA256 (100,000 iterations) makes offline PIN
    guessing ~100,000x slower than plain HMAC while mutual authentication prevents
    forging a profile without knowing the PIN.
  - Strictly private/loopback/link-local IPv4 peers only; UDP discovery strictly
    requires the advertised host IP to equal the UDP packet sender IP (`peer_ip`).
  - Total per-request wall-clock deadline (default 8s) terminates slowloris /
    byte-by-byte drip-feed clients cleanly.
  - Transfers ONLY portable Resume Notes and Card Layouts produced by
    profile_sync.export_profile() (no SteamIDs, secrets, or paths).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import profile_sync

PROTOCOL = "continue-lan-v2"
DISCOVERY_MAGIC = "continue-lan-discover-v1"
DISCOVERY_PORT = 47893
DEFAULT_TTL_SECONDS = 180
REQUEST_DEADLINE_SECONDS = 8.0
SOCKET_READ_TIMEOUT_SECONDS = 5.0
MAX_PIN_ATTEMPTS = 5
NONCE_TTL_SECONDS = 30.0
MAX_ACTIVE_NONCES = 32
MAX_CHALLENGE_BYTES = 4096
MAX_REQUEST_BYTES = 8192
MAX_RESPONSE_BYTES = (profile_sync.MAX_PROFILE_BYTES * 2) + 16384
MAX_DISCOVERED_PEERS = 16
PBKDF2_ITERATIONS = 100_000

# RFC 3526 Section 3 — 2048-bit MODP Group (Group 14), generator g = 2.
_DH_G = 2
_DH_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D"
    "C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D"
    "670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9"
    "DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AACAA68FFFFFFFFFFFFFFFF",
    16,
)
_DH_BYTES = 256

_PIN_DIGITS_RE = re.compile(r"^\d{6}$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_NONCE_RE = re.compile(r"^[0-9a-fA-F]{16,64}$")
_HEX_PUB_RE = re.compile(r"^[0-9a-fA-F]{64,600}$")


def _is_lan_ipv4(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if not isinstance(ip, ipaddress.IPv4Address):
        return False
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        return False
    return bool(ip.is_private or ip.is_loopback or ip.is_link_local)


def validate_address(address: Any) -> Tuple[str, int]:
    """Validate 'IPv4:port' strictly limited to private/loopback/link-local IPv4."""
    if not isinstance(address, str):
        raise ValueError("invalid_address")
    text = address.strip()
    if text.startswith("http://"):
        text = text[7:].rstrip("/")
    elif text.startswith("continue-sync://"):
        text = text[16:].rstrip("/")
    if ":" not in text or text.count(":") != 1:
        raise ValueError("invalid_address")
    host, port_s = text.split(":", 1)
    host = host.strip()
    port_s = port_s.strip()
    if not _is_lan_ipv4(host):
        raise ValueError("invalid_address")
    if not port_s.isdigit():
        raise ValueError("invalid_address")
    port = int(port_s)
    if not (1024 <= port <= 65535):
        raise ValueError("invalid_address")
    return host, port


def normalize_pin(pin: Any) -> str:
    """Normalize a 6-digit PIN (allowing optional spaces or dashes)."""
    if not isinstance(pin, str):
        raise ValueError("invalid_pin")
    digits = re.sub(r"[\s-]+", "", pin)
    if not _PIN_DIGITS_RE.match(digits):
        raise ValueError("invalid_pin")
    return digits


def detect_lan_ipv4() -> str:
    """Best-effort local private IPv4 address without sending any network packets."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            ip = s.getsockname()[0]
            if _is_lan_ipv4(ip) and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _is_lan_ipv4(ip) and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _canonical_json_bytes(obj: Dict[str, Any]) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _dh_keypair() -> Tuple[int, int]:
    priv = secrets.randbits(256) | (1 << 255) | 1
    pub = pow(_DH_G, priv, _DH_P)
    return priv, pub


def _parse_dh_pub(raw: Any) -> Optional[int]:
    if not isinstance(raw, str) or not _HEX_PUB_RE.match(raw):
        return None
    try:
        val = int(raw, 16)
    except ValueError:
        return None
    if val <= 1 or val >= _DH_P - 1:
        return None
    return val


def _derive_session_keys(
    pin: str,
    server_nonce: str,
    client_nonce: str,
    client_pub: int,
    server_pub: int,
    shared_secret: int,
) -> Tuple[bytes, bytes, bytes, bytes]:
    """Derive independent keys (k_c2s, k_s2c, k_enc, k_mac) from DH shared secret + PBKDF2(PIN)."""
    salt = f"{PROTOCOL}:{server_nonce}:{client_nonce}".encode("ascii")
    pin_kdf = hashlib.pbkdf2_hmac("sha256", pin.encode("ascii"), salt, PBKDF2_ITERATIONS, dklen=32)
    shared_bytes = shared_secret.to_bytes(_DH_BYTES, "big")
    transcript = shared_bytes + b"|" + f"{client_pub:x}:{server_pub:x}".encode("ascii")
    master = hmac.new(pin_kdf, transcript, "sha256").digest()
    k_c2s = hmac.new(master, b"c2s", "sha256").digest()
    k_s2c = hmac.new(master, b"s2c", "sha256").digest()
    k_enc = hmac.new(master, b"enc", "sha256").digest()
    k_mac = hmac.new(master, b"mac", "sha256").digest()
    return k_c2s, k_s2c, k_enc, k_mac


def _ctr_xor(key: bytes, data: bytes) -> bytes:
    """SHA-256 CTR stream cipher XOR (pure stdlib, ~0.5 ms per 100 KB)."""
    if not data:
        return b""
    n = len(data)
    blocks = (n + 31) // 32
    stream = b"".join(hashlib.sha256(key + struct.pack(">I", i)).digest() for i in range(blocks))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(n, "big")


def _client_proof(k_c2s: bytes, server_nonce: str, client_nonce: str) -> str:
    return hmac.new(k_c2s, f"{server_nonce}:{client_nonce}".encode("ascii"), "sha256").hexdigest()


def _ciphertext_mac(k_mac: bytes, server_nonce: str, client_nonce: str, sha256_hex: str, ciphertext: bytes) -> str:
    prefix = f"{server_nonce}:{client_nonce}:{sha256_hex}:".encode("ascii")
    return hmac.new(k_mac, prefix + ciphertext, "sha256").hexdigest()


def _server_proof(k_s2c: bytes, server_nonce: str, client_nonce: str, sha256_hex: str, ct_mac: str) -> str:
    msg = f"{server_nonce}:{client_nonce}:{sha256_hex}:{ct_mac}".encode("ascii")
    return hmac.new(k_s2c, msg, "sha256").hexdigest()


class _DeadlineRawIO(io.RawIOBase):
    """Raw socket reader enforcing a strict total wall-clock request deadline (defeats drip-feed)."""

    def __init__(self, sock: socket.socket, deadline: float, per_read_timeout: float) -> None:
        self._sock = sock
        self._deadline = deadline
        self._per_read = per_read_timeout

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        rem = self._deadline - time.monotonic()
        if rem <= 0:
            raise socket.timeout("request deadline exceeded")
        self._sock.settimeout(min(self._per_read, max(0.01, rem)))
        return self._sock.recv_into(b)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirects blocked", headers, fp)


def _lan_opener() -> urllib.request.OpenerDirector:
    # Disable OS proxies so VPN/WinINET settings never intercept local LAN transfers.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler)


def _read_limited(resp, limit: int) -> bytes:
    chunks = []
    total = 0
    while True:
        chunk = resp.read(16384)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValueError("payload_too_large")
        chunks.append(chunk)
    return b"".join(chunks)


class LanShareSession:
    """Ephemeral, mutually-authenticated encrypted local HTTP server for one profile export."""

    def __init__(
        self,
        data_dir: Union[str, os.PathLike],
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        bind_host: str = "0.0.0.0",
        display_host: Optional[str] = None,
        advertise: bool = True,
        discovery_port: int = DISCOVERY_PORT,
        request_deadline: float = REQUEST_DEADLINE_SECONDS,
    ) -> None:
        self.data_dir = Path(data_dir)
        if (
            isinstance(ttl_seconds, (int, float))
            and not isinstance(ttl_seconds, bool)
            and math.isfinite(ttl_seconds)
        ):
            self.ttl_seconds = max(15, min(int(ttl_seconds), 600))
        else:
            self.ttl_seconds = DEFAULT_TTL_SECONDS
        if (
            isinstance(request_deadline, (int, float))
            and not isinstance(request_deadline, bool)
            and math.isfinite(request_deadline)
        ):
            self.request_deadline = max(0.3, min(float(request_deadline), 30.0))
        else:
            self.request_deadline = REQUEST_DEADLINE_SECONDS
        self.snapshot = profile_sync.export_profile(self.data_dir)
        self.snapshot_bytes = _canonical_json_bytes(self.snapshot)
        self.sha256 = hashlib.sha256(self.snapshot_bytes).hexdigest()
        self.pin = f"{secrets.randbelow(1_000_000):06d}"
        self.notes_count = len(self.snapshot.get("resume_notes") or {})
        self.layouts_count = len(self.snapshot.get("card_layout") or {})

        self._lock = threading.Lock()
        # nonce -> (dh_priv, dh_pub, expires_at)
        self._nonces: Dict[str, Tuple[int, int, float]] = {}
        self._failed_attempts = 0
        self._locked = False
        self._transferred = False
        self._closed = False
        self._expires_at = time.monotonic() + self.ttl_seconds

        session = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = min(SOCKET_READ_TIMEOUT_SECONDS, session.request_deadline)

            def setup(self):
                self._req_deadline = time.monotonic() + session.request_deadline
                self.request.settimeout(self.timeout)
                self.connection = self.request
                self.rfile = io.BufferedReader(_DeadlineRawIO(self.connection, self._req_deadline, self.timeout), buffer_size=4096)
                self.wfile = self.connection.makefile("wb", self.wbufsize)

            def log_message(self, fmt, *args):
                pass

            def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
                raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)

            def _check_peer(self) -> bool:
                client_ip = self.client_address[0] if self.client_address else ""
                if not _is_lan_ipv4(client_ip):
                    self._send_json(403, {"ok": False, "error": "forbidden"})
                    return False
                if self.headers.get("Origin") or self.headers.get("Sec-Fetch-Site") == "cross-site":
                    self._send_json(403, {"ok": False, "error": "forbidden"})
                    return False
                return True

            def do_GET(self):
                if not self._check_peer():
                    return
                if self.path != "/continue-lan/v2/challenge":
                    self._send_json(404, {"ok": False, "error": "not_found"})
                    return
                challenge, err = session._issue_challenge()
                if err or challenge is None:
                    self._send_json(403, {"ok": False, "error": err or "expired"})
                    return
                nonce, dh_pub_hex = challenge
                self._send_json(200, {"ok": True, "protocol": PROTOCOL, "nonce": nonce, "dh_pub": dh_pub_hex})

            def do_POST(self):
                if not self._check_peer():
                    return
                if self.path != "/continue-lan/v2/profile":
                    self._send_json(404, {"ok": False, "error": "not_found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                if length <= 0 or length > MAX_REQUEST_BYTES:
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                try:
                    chunks = []
                    remaining = length
                    while remaining > 0:
                        if time.monotonic() >= self._req_deadline:
                            raise socket.timeout("request deadline exceeded")
                        piece = self.rfile.read(min(remaining, 4096))
                        if not piece:
                            raise ValueError("truncated_body")
                        chunks.append(piece)
                        remaining -= len(piece)
                    body = json.loads(b"".join(chunks).decode("utf-8"))
                except (OSError, UnicodeDecodeError, ValueError):
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                if not isinstance(body, dict):
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                nonce = body.get("nonce")
                client_nonce = body.get("client_nonce")
                client_dh_pub = body.get("dh_pub")
                proof = body.get("proof")
                preview = bool(body.get("preview", True))
                exp_sha = body.get("expected_sha256")
                code, reply, close_after = session._verify_and_serve(
                    nonce, client_nonce, client_dh_pub, proof, preview, exp_sha
                )
                self._send_json(code, reply)
                if close_after:
                    threading.Thread(target=session._delayed_close, daemon=True).start()

        class _LanHTTPServer(ThreadingHTTPServer):
            request_queue_size = 64

        self._server = _LanHTTPServer((bind_host, 0), _Handler)
        self._server.daemon_threads = True
        self.port = int(self._server.server_port)
        self._bind_host = bind_host
        self._explicit_display_host = display_host
        self.host = display_host or (bind_host if bind_host != "0.0.0.0" else detect_lan_ipv4())
        self.address = f"{self.host}:{self.port}"
        self.device_label = "Continue-PC" if os.name == "nt" else "Continue-Deck"
        self._disc_stop = threading.Event()
        self._disc_sock: Optional[socket.socket] = None
        self._disc_thread: Optional[threading.Thread] = None

        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, name="continue-lan-sync", daemon=True
        )
        self._thread.start()
        if advertise and isinstance(discovery_port, int) and 1024 <= discovery_port <= 65535:
            self._start_discovery_responder(bind_host, discovery_port)
        self._timer = threading.Timer(self.ttl_seconds, self.close)
        self._timer.daemon = True
        self._timer.start()

    @staticmethod
    def _local_ip_for_peer(peer_ip: str, fallback: str) -> str:
        """Resolve the local IPv4 interface address that routes back to peer_ip."""
        if peer_ip.startswith("127."):
            return peer_ip
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route_sock:
                route_sock.connect((peer_ip, 80))
                local_ip = route_sock.getsockname()[0]
                if _is_lan_ipv4(local_ip):
                    return local_ip
        except OSError:
            pass
        return fallback

    def _start_discovery_responder(self, bind_host: str, discovery_port: int) -> None:
        """Listen for opt-in LAN UDP discovery probes ONLY while this share session is active.

        Replies contain ONLY anonymous device class ('Continue-PC' / 'Continue-Deck'),
        private IPv4:port, and remaining TTL — NEVER the PIN, hostname, username, or SteamID.
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((bind_host, discovery_port))
            sock.settimeout(0.25)
        except OSError:
            return
        self._disc_sock = sock

        def _serve_udp() -> None:
            try:
                while not self._disc_stop.is_set():
                    try:
                        data, peer = sock.recvfrom(512)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    peer_ip = peer[0] if peer else ""
                    if not _is_lan_ipv4(peer_ip):
                        continue
                    try:
                        probe = json.loads(data.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        continue
                    if not isinstance(probe, dict) or probe.get("magic") != DISCOVERY_MAGIC:
                        continue
                    st = self.status()
                    if not st.get("active"):
                        break
                    if self._bind_host == "0.0.0.0" and not self._explicit_display_host:
                        adv_host = self._local_ip_for_peer(peer_ip, self.host)
                        adv_addr = f"{adv_host}:{self.port}"
                    else:
                        adv_addr = self.address
                    reply = json.dumps({
                        "magic": DISCOVERY_MAGIC,
                        "protocol": PROTOCOL,
                        "address": adv_addr,
                        "device": self.device_label,
                        "expires_in": st["expires_in"],
                    }, separators=(",", ":")).encode("utf-8")
                    try:
                        sock.sendto(reply, peer)
                    except OSError:
                        pass
            finally:
                try:
                    sock.close()
                except OSError:
                    pass

        self._disc_thread = threading.Thread(target=_serve_udp, name="continue-lan-disc", daemon=True)
        self._disc_thread.start()

    def _issue_challenge(self) -> Tuple[Optional[Tuple[str, str]], Optional[str]]:
        now = time.monotonic()
        with self._lock:
            if self._closed or now >= self._expires_at:
                return None, "expired"
            if self._locked:
                return None, "locked"
            if self._transferred:
                return None, "expired"
            self._nonces = {k: v for k, v in self._nonces.items() if v[2] > now}
            if len(self._nonces) >= MAX_ACTIVE_NONCES:
                oldest = min(self._nonces, key=lambda k: self._nonces[k][2])
                self._nonces.pop(oldest, None)
            nonce = secrets.token_hex(16)
            dh_priv, dh_pub = _dh_keypair()
            self._nonces[nonce] = (dh_priv, dh_pub, now + NONCE_TTL_SECONDS)
            return (nonce, f"{dh_pub:x}"), None

    def _verify_and_serve(
        self,
        nonce: Any,
        client_nonce: Any,
        client_dh_pub: Any,
        proof: Any,
        preview: bool,
        expected_sha256: Any = None,
    ) -> Tuple[int, Dict[str, Any], bool]:
        now = time.monotonic()
        with self._lock:
            if self._closed or now >= self._expires_at or self._transferred:
                return 403, {"ok": False, "error": "expired"}, False
            if self._locked:
                return 403, {"ok": False, "error": "locked"}, True
            if (
                not isinstance(nonce, str)
                or not isinstance(client_nonce, str)
                or not _NONCE_RE.match(client_nonce)
                or not isinstance(proof, str)
            ):
                return 400, {"ok": False, "error": "bad_request"}, False
            c_pub = _parse_dh_pub(client_dh_pub)
            if c_pub is None:
                return 400, {"ok": False, "error": "bad_request"}, False
            slot = self._nonces.pop(nonce, None)
            if slot is None or slot[2] < now:
                return 403, {"ok": False, "error": "expired"}, False
            s_priv, s_pub, _exp = slot
            shared = pow(c_pub, s_priv, _DH_P)
            k_c2s, k_s2c, k_enc, k_mac = _derive_session_keys(
                self.pin, nonce, client_nonce, c_pub, s_pub, shared
            )
            expected = _client_proof(k_c2s, nonce, client_nonce)
            if not hmac.compare_digest(proof.lower(), expected):
                self._failed_attempts += 1
                if self._failed_attempts >= MAX_PIN_ATTEMPTS:
                    self._locked = True
                    return 403, {"ok": False, "error": "locked"}, True
                return 403, {"ok": False, "error": "invalid_pin"}, False
            if expected_sha256 is not None:
                if not isinstance(expected_sha256, str) or not hmac.compare_digest(expected_sha256.lower(), self.sha256):
                    return 409, {"ok": False, "error": "profile_changed"}, False
            close_after = False
            if not preview:
                self._transferred = True
                close_after = True
            ct = _ctr_xor(k_enc, self.snapshot_bytes)
            ct_mac = _ciphertext_mac(k_mac, nonce, client_nonce, self.sha256, ct)
            s_proof = _server_proof(k_s2c, nonce, client_nonce, self.sha256, ct_mac)
            return 200, {
                "ok": True,
                "protocol": PROTOCOL,
                "sha256": self.sha256,
                "ciphertext": base64.b64encode(ct).decode("ascii"),
                "mac": ct_mac,
                "server_proof": s_proof,
            }, close_after

    def _delayed_close(self) -> None:
        time.sleep(0.25)
        self.close()

    def status(self) -> Dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            remaining = max(0, int(round(self._expires_at - now)))
            active = not self._closed and remaining > 0 and not self._locked and not self._transferred
            return {
                "ok": True,
                "active": active,
                "address": self.address if active else "",
                "pin": self.pin if active else "",
                "expires_in": remaining if active else 0,
                "notes_count": self.notes_count,
                "layouts_count": self.layouts_count,
                "sha256": self.sha256,
                "transferred": self._transferred,
                "locked": self._locked,
            }

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._disc_stop.set()
            if self._disc_sock is not None:
                self._disc_sock.close()
        except Exception:
            pass
        try:
            self._timer.cancel()
        except Exception:
            pass
        try:
            self._server.shutdown()
            self._server.server_close()
        except Exception:
            pass


def discover_lan_peers(
    timeout: float = 1.2,
    *,
    port: int = DISCOVERY_PORT,
    targets: Optional[Tuple[str, ...]] = None,
) -> list[Dict[str, Any]]:
    """Discover active Continue? LAN share peers on the local Wi-Fi via UDP probe.

    Validates every returned address strictly as private/loopback/link-local IPv4:port
    AND requires the advertised host IP to match the UDP packet sender IP (`peer_ip`),
    blocking third-party address spoofing. Never raises.
    """
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not math.isfinite(timeout):
        timeout = 1.2
    budget = max(0.15, min(float(timeout), 3.0))
    if not isinstance(port, int) or isinstance(port, bool) or not (1024 <= port <= 65535):
        return []
    probe = json.dumps({"magic": DISCOVERY_MAGIC}, separators=(",", ":")).encode("utf-8")
    dests = targets if targets is not None else ("255.255.255.255", "127.0.0.1")
    found: Dict[str, Dict[str, Any]] = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(0.15)
            for host in dests:
                try:
                    sock.sendto(probe, (host, port))
                except OSError:
                    continue
            deadline = time.monotonic() + budget
            while time.monotonic() < deadline and len(found) < MAX_DISCOVERED_PEERS:
                try:
                    raw, peer = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                peer_ip = peer[0] if peer else ""
                if not _is_lan_ipv4(peer_ip):
                    continue
                try:
                    msg = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(msg, dict) or msg.get("magic") != DISCOVERY_MAGIC or msg.get("protocol") != PROTOCOL:
                    continue
                try:
                    h, p = validate_address(msg.get("address"))
                except ValueError:
                    continue
                # Anti-spoofing: advertised host MUST match the actual UDP sender IP.
                if h != peer_ip:
                    continue
                clean_addr = f"{h}:{p}"
                dev = str(msg.get("device") or "Continue")
                if dev not in ("Continue-PC", "Continue-Deck"):
                    dev = "Continue"
                exp_raw = msg.get("expires_in", 0)
                exp = max(0, min(int(exp_raw), 600)) if isinstance(exp_raw, int) and not isinstance(exp_raw, bool) else 0
                found[clean_addr] = {"address": clean_addr, "device": dev, "expires_in": exp}
    except OSError:
        return []
    return list(found.values())


class LanSyncManager:
    """Thread-safe manager holding at most one active opt-in LAN share session."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session: Optional[LanShareSession] = None

    def start(self, data_dir: Union[str, os.PathLike], *, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> Dict[str, Any]:
        with self._lock:
            if self._session is not None:
                self._session.close()
                self._session = None
            self._session = LanShareSession(data_dir, ttl_seconds=ttl_seconds)
            return self._session.status()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            if self._session is None:
                return {"ok": True, "active": False, "address": "", "pin": "", "expires_in": 0, "transferred": False, "locked": False}
            st = self._session.status()
            if not st["active"]:
                self._session.close()
            return st

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if self._session is not None:
                self._session.close()
                self._session = None
        return {"ok": True, "active": False, "address": "", "pin": "", "expires_in": 0, "transferred": False, "locked": False}


def receive_profile_from_lan(
    data_dir: Union[str, os.PathLike],
    address: str,
    pin: str,
    *,
    mode: str = "merge",
    dry_run: bool = True,
    expected_sha256: Optional[str] = None,
    timeout: float = 5.0,
) -> Dict[str, Any]:
    """Fetch a mutually-authenticated encrypted profile from a local LAN peer and preview/import it."""
    if mode not in ("merge", "replace"):
        return {"ok": False, "error": "invalid_mode"}
    try:
        host, port = validate_address(address)
    except ValueError:
        return {"ok": False, "error": "invalid_address"}
    try:
        clean_pin = normalize_pin(pin)
    except ValueError:
        return {"ok": False, "error": "invalid_pin"}
    if expected_sha256 is not None:
        if not isinstance(expected_sha256, str) or not _SHA256_RE.match(expected_sha256):
            return {"ok": False, "error": "profile_changed"}

    opener = _lan_opener()
    base_url = f"http://{host}:{port}"

    # Step 1: fetch single-use nonce + ephemeral DH public key from peer
    try:
        req_c = urllib.request.Request(f"{base_url}/continue-lan/v2/challenge", method="GET")
        with opener.open(req_c, timeout=timeout) as resp:
            c_data = json.loads(_read_limited(resp, MAX_CHALLENGE_BYTES).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read(1024).decode("utf-8", errors="replace"))
            code = str(err_body.get("error") or "unreachable")
        except Exception:
            code = "unreachable"
        finally:
            try:
                exc.close()
            except Exception:
                pass
        return {"ok": False, "error": code}
    except (OSError, ValueError):
        return {"ok": False, "error": "unreachable"}

    if not isinstance(c_data, dict) or c_data.get("protocol") != PROTOCOL or not isinstance(c_data.get("nonce"), str):
        return {"ok": False, "error": "unreachable"}
    nonce = c_data["nonce"]
    s_pub = _parse_dh_pub(c_data.get("dh_pub"))
    if not _NONCE_RE.match(nonce) or s_pub is None:
        return {"ok": False, "error": "auth_failed"}

    # Step 2: generate ephemeral DH pair + client_nonce, derive session keys, send client proof
    client_nonce = secrets.token_hex(16)
    c_priv, c_pub = _dh_keypair()
    shared = pow(s_pub, c_priv, _DH_P)
    k_c2s, k_s2c, k_enc, k_mac = _derive_session_keys(
        clean_pin, nonce, client_nonce, c_pub, s_pub, shared
    )
    proof = _client_proof(k_c2s, nonce, client_nonce)

    req_body: Dict[str, Any] = {
        "nonce": nonce,
        "client_nonce": client_nonce,
        "dh_pub": f"{c_pub:x}",
        "proof": proof,
        "preview": bool(dry_run),
    }
    if expected_sha256 is not None:
        req_body["expected_sha256"] = expected_sha256.lower()
    payload_bytes = json.dumps(req_body).encode("utf-8")
    try:
        req_p = urllib.request.Request(
            f"{base_url}/continue-lan/v2/profile",
            data=payload_bytes,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with opener.open(req_p, timeout=timeout) as resp:
            p_data = json.loads(_read_limited(resp, MAX_RESPONSE_BYTES).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read(1024).decode("utf-8", errors="replace"))
            code = str(err_body.get("error") or "invalid_pin")
        except Exception:
            code = "invalid_pin" if exc.code == 403 else "unreachable"
        finally:
            try:
                exc.close()
            except Exception:
                pass
        return {"ok": False, "error": code}
    except (OSError, ValueError):
        return {"ok": False, "error": "unreachable"}

    if not isinstance(p_data, dict) or not p_data.get("ok") or p_data.get("protocol") != PROTOCOL:
        return {"ok": False, "error": "auth_failed"}

    claimed_sha = p_data.get("sha256")
    ct_b64 = p_data.get("ciphertext")
    ct_mac = p_data.get("mac")
    s_proof = p_data.get("server_proof")
    if (
        not isinstance(claimed_sha, str)
        or not _SHA256_RE.match(claimed_sha)
        or not isinstance(ct_b64, str)
        or not isinstance(ct_mac, str)
        or not isinstance(s_proof, str)
    ):
        return {"ok": False, "error": "auth_failed"}
    claimed_sha_l = claimed_sha.lower()

    # Step 3: verify server proof and ciphertext MAC BEFORE decrypting or parsing JSON
    try:
        ct = base64.b64decode(ct_b64.encode("ascii"), validate=True)
    except Exception:
        return {"ok": False, "error": "auth_failed"}
    if len(ct) > profile_sync.MAX_PROFILE_BYTES + 1024:
        return {"ok": False, "error": "auth_failed"}

    expected_mac = _ciphertext_mac(k_mac, nonce, client_nonce, claimed_sha_l, ct)
    expected_s_proof = _server_proof(k_s2c, nonce, client_nonce, claimed_sha_l, expected_mac)
    if not hmac.compare_digest(ct_mac.lower(), expected_mac) or not hmac.compare_digest(s_proof.lower(), expected_s_proof):
        return {"ok": False, "error": "auth_failed"}

    try:
        plaintext = _ctr_xor(k_enc, ct)
        profile = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {"ok": False, "error": "auth_failed"}
    if not isinstance(profile, dict):
        return {"ok": False, "error": "import_failed"}

    computed_sha = hashlib.sha256(_canonical_json_bytes(profile)).hexdigest()
    if computed_sha != claimed_sha_l:
        return {"ok": False, "error": "profile_changed"}
    if expected_sha256 is not None and computed_sha != expected_sha256.lower():
        return {"ok": False, "error": "profile_changed"}

    try:
        summary = profile_sync.import_profile(data_dir, profile, mode=mode, dry_run=bool(dry_run))
    except (OSError, ValueError):
        return {"ok": False, "error": "import_failed"}
    summary["sha256"] = computed_sha
    summary["peer"] = f"{host}:{port}"
    return summary
