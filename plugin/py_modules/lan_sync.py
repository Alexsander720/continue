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
import http.client
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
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


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirects blocked", headers, fp)


class _DeadlineHTTPResponse(http.client.HTTPResponse):
    _deadline_timer = None

    def close(self):
        try:
            super().close()
        finally:
            if self._deadline_timer is not None:
                self._deadline_timer.cancel()
                self._deadline_timer = None


class _DeadlineHTTPConnection(http.client.HTTPConnection):
    """Interrupt all response reads even when the peer never stops trickling bytes."""

    response_class = _DeadlineHTTPResponse

    def __init__(self, *args, deadline, **kwargs):
        self._deadline = deadline
        self._deadline_timer = None
        super().__init__(*args, **kwargs)

    def connect(self):
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("response deadline exceeded")
        self.timeout = min(self.timeout, remaining)
        super().connect()
        active_socket = self.sock

        def expire():
            # close alone leaves a socket.makefile reader blocked on some platforms.
            try:
                active_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            finally:
                active_socket.close()

        self._deadline_timer = threading.Timer(max(0, self._deadline - time.monotonic()), expire)
        self._deadline_timer.daemon = True
        self._deadline_timer.start()

    def close(self):
        if self._deadline_timer is not None:
            self._deadline_timer.cancel()
        super().close()

    def getresponse(self):
        # HTTPConnection detaches Connection: close sockets during getresponse;
        # the response must own the watchdog until its body (including chunk metadata) is closed.
        timer, self._deadline_timer = self._deadline_timer, None
        try:
            response = super().getresponse()
        except BaseException:
            if timer is not None:
                timer.cancel()
            raise
        response._deadline_timer = timer
        return response


class _DeadlineHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        deadline = getattr(req, "_continue_deadline", None)
        if deadline is None:
            return super().http_open(req)
        return self.do_open(lambda *args, **kwargs: _DeadlineHTTPConnection(
            *args, deadline=deadline, **kwargs), req)


def _lan_opener() -> urllib.request.OpenerDirector:
    # Disable OS proxies so VPN/WinINET settings never intercept local LAN transfers.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler, _DeadlineHTTPHandler)


def _read_limited(resp, limit: int, deadline=None) -> bytes:
    if deadline is None:
        deadline = time.monotonic() + REQUEST_DEADLINE_SECONDS
    chunks = []
    total = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("response deadline exceeded")
        # urllib HTTPResponse exposes the socket through fp.raw. Test/file
        # responses may instead expose settimeout directly, or have no socket.
        raw = getattr(getattr(resp, "fp", None), "raw", None)
        sock = getattr(raw, "_sock", None) or resp
        if hasattr(sock, "settimeout"):
            sock.settimeout(remaining)
        read = getattr(resp, "read1", None) or resp.read
        chunk = read(min(16384, limit - total + 1))
        if time.monotonic() >= deadline:
            raise socket.timeout("response deadline exceeded")
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValueError("payload_too_large")
        chunks.append(chunk)
    return b"".join(chunks)


_HTTP_STATUS = {
    200: "OK",
    400: "Bad Request",
    403: "Forbidden",
    404: "Not Found",
    409: "Conflict",
    501: "Not Implemented",
}
_HTTP_HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")


def _read_socket_line(conn: socket.socket, deadline: float, per_read_timeout: float, limit: int) -> bytes:
    """Read one CRLF-terminated HTTP line under the request-wide deadline."""
    line = bytearray()
    while len(line) <= limit:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("request deadline exceeded")
        conn.settimeout(min(per_read_timeout, max(0.01, remaining)))
        chunk = conn.recv(1)
        if not chunk:
            if not line:
                return b""
            raise ValueError("truncated_http_line")
        line.extend(chunk)
        if chunk == b"\n":
            if not line.endswith(b"\r\n"):
                raise ValueError("invalid_http_line")
            return bytes(line[:-2])
    raise ValueError("http_line_too_long")


def _read_http_request(conn: socket.socket, deadline: float, per_read_timeout: float):
    request_line = _read_socket_line(conn, deadline, per_read_timeout, 8192)
    if not request_line:
        return None
    try:
        parts = request_line.decode("iso-8859-1").split()
    except UnicodeDecodeError:
        raise ValueError("invalid_request_line")
    if len(parts) != 3 or parts[2] not in ("HTTP/1.0", "HTTP/1.1"):
        raise ValueError("invalid_request_line")
    method, path, version = parts
    headers = {}
    total = 0
    while True:
        line = _read_socket_line(conn, deadline, per_read_timeout, 8192)
        total += len(line) + 2
        if total > 16384:
            raise ValueError("http_headers_too_large")
        if line == b"":
            break
        if line[:1] in (b" ", b"\t") or b":" not in line:
            raise ValueError("invalid_http_header")
        raw_name, raw_value = line.split(b":", 1)
        name = raw_name.decode("ascii", errors="strict")
        if not _HTTP_HEADER_NAME.fullmatch(name):
            raise ValueError("invalid_http_header")
        value = raw_value.decode("iso-8859-1").strip(" \t")
        headers.setdefault(name.lower(), []).append(value)
    return method.upper(), path, version, headers


def _send_json_response(conn: socket.socket, code: int, payload: Dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    now = time.gmtime()
    weekday = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[now.tm_wday]
    month = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[now.tm_mon - 1]
    date = f"{weekday}, {now.tm_mday:02d} {month} {now.tm_year:04d} {now.tm_hour:02d}:{now.tm_min:02d}:{now.tm_sec:02d} GMT"
    headers = (
        f"HTTP/1.1 {code} {_HTTP_STATUS[code]}\r\n"
        f"Server: BaseHTTP/0.6 Python/{sys.version.split()[0]}\r\n"
        f"Date: {date}\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        f"Content-Length: {len(raw)}\r\n"
        "Cache-Control: no-store\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii")
    conn.sendall(headers + raw)


class _LanHTTPServer:
    """Small IPv4 accept loop replacing Decky's unavailable http.server/socketserver."""

    def __init__(self, address, handler, request_timeout):
        self._handler = handler
        self._slots = threading.BoundedSemaphore(8)
        # Keep the timeout visible for diagnostics/tests that used the old handler class.
        self.RequestHandlerClass = type("_LanRequestHandler", (), {"timeout": request_timeout})
        self._stopping = threading.Event()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind(address)
            self._socket.listen(64)
            self._socket.settimeout(0.2)
        except Exception:
            self._socket.close()
            raise
        self.server_port = int(self._socket.getsockname()[1])

    def serve_forever(self, poll_interval=0.05):
        while not self._stopping.is_set():
            try:
                conn, peer = self._socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not self._slots.acquire(blocking=False):
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            try:
                threading.Thread(target=self._serve_one, args=(conn, peer),
                                 name="continue-lan-client", daemon=True).start()
            except Exception:
                try:
                    conn.close()
                finally:
                    self._slots.release()
                raise

    def _serve_one(self, conn, peer):
        try:
            self._handler(conn, peer)
        except (OSError, ValueError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
            finally:
                self._slots.release()

    def shutdown(self):
        self._stopping.set()

    def server_close(self):
        self._stopping.set()
        try:
            self._socket.close()
        except OSError:
            pass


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

        def _handle_client(conn: socket.socket, client_address) -> None:
            deadline = time.monotonic() + session.request_deadline
            per_read_timeout = min(SOCKET_READ_TIMEOUT_SECONDS, session.request_deadline)
            try:
                request = _read_http_request(conn, deadline, per_read_timeout)
            except ValueError:
                _send_json_response(conn, 400, {"ok": False, "error": "bad_request"})
                return
            except OSError:
                return
            if request is None:
                return
            method, request_path, _version, headers = request

            client_ip = client_address[0] if client_address else ""
            if (not _is_lan_ipv4(client_ip)
                    or any(value for value in headers.get("origin", ()))
                    or any(value.lower() == "cross-site" for value in headers.get("sec-fetch-site", ()))):
                _send_json_response(conn, 403, {"ok": False, "error": "forbidden"})
                return

            if method == "GET":
                if request_path != "/continue-lan/v2/challenge":
                    _send_json_response(conn, 404, {"ok": False, "error": "not_found"})
                    return
                challenge, err = session._issue_challenge()
                if err or challenge is None:
                    _send_json_response(conn, 403, {"ok": False, "error": err or "expired"})
                    return
                nonce, dh_pub_hex = challenge
                _send_json_response(conn, 200, {
                    "ok": True, "protocol": PROTOCOL, "nonce": nonce, "dh_pub": dh_pub_hex,
                })
                return
            if method != "POST":
                _send_json_response(conn, 501, {"ok": False, "error": "not_implemented"})
                return
            if request_path != "/continue-lan/v2/profile":
                _send_json_response(conn, 404, {"ok": False, "error": "not_found"})
                return

            lengths = headers.get("content-length", ())
            try:
                if "transfer-encoding" in headers or len(lengths) > 1:
                    raise ValueError("ambiguous body length")
                raw_length = lengths[0] if lengths else "0"
                if not re.fullmatch(r"[0-9]+", raw_length):
                    raise ValueError("invalid body length")
                length = int(raw_length)
            except ValueError:
                _send_json_response(conn, 400, {"ok": False, "error": "bad_request"})
                return
            if length <= 0 or length > MAX_REQUEST_BYTES:
                _send_json_response(conn, 400, {"ok": False, "error": "bad_request"})
                return
            try:
                chunks = []
                remaining = length
                while remaining > 0:
                    time_left = deadline - time.monotonic()
                    if time_left <= 0:
                        raise socket.timeout("request deadline exceeded")
                    conn.settimeout(min(per_read_timeout, max(0.01, time_left)))
                    piece = conn.recv(min(remaining, 4096))
                    if not piece:
                        raise ValueError("truncated_body")
                    chunks.append(piece)
                    remaining -= len(piece)
                body = json.loads(b"".join(chunks).decode("utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                _send_json_response(conn, 400, {"ok": False, "error": "bad_request"})
                return
            if not isinstance(body, dict):
                _send_json_response(conn, 400, {"ok": False, "error": "bad_request"})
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
            _send_json_response(conn, code, reply)
            if close_after:
                threading.Thread(target=session._delayed_close, daemon=True).start()

        self._server = _LanHTTPServer(
            (bind_host, 0), _handle_client,
            min(SOCKET_READ_TIMEOUT_SECONDS, self.request_deadline),
        )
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
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((bind_host, discovery_port))
            sock.settimeout(0.25)
        except OSError:
            if sock is not None:
                sock.close()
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
    deadline = time.monotonic() + timeout
    try:
        req_c = urllib.request.Request(f"{base_url}/continue-lan/v2/challenge", method="GET")
        req_c._continue_deadline = deadline
        with opener.open(req_c, timeout=timeout) as resp:
            c_data = json.loads(_read_limited(resp, MAX_CHALLENGE_BYTES, deadline).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(_read_limited(exc, 1024, deadline).decode("utf-8", errors="replace"))
            code = str(err_body.get("error") or "unreachable")
        except Exception:
            code = "unreachable"
        finally:
            try:
                exc.close()
            except Exception:
                pass
        return {"ok": False, "error": code}
    except (OSError, ValueError, http.client.HTTPException):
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
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("response deadline exceeded")
        req_p = urllib.request.Request(
            f"{base_url}/continue-lan/v2/profile",
            data=payload_bytes,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        req_p._continue_deadline = deadline
        with opener.open(req_p, timeout=remaining) as resp:
            p_data = json.loads(_read_limited(resp, MAX_RESPONSE_BYTES, deadline).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(_read_limited(exc, 1024, deadline).decode("utf-8", errors="replace"))
            code = str(err_body.get("error") or "invalid_pin")
        except Exception:
            code = "invalid_pin" if exc.code == 403 else "unreachable"
        finally:
            try:
                exc.close()
            except Exception:
                pass
        return {"ok": False, "error": code}
    except (OSError, ValueError, http.client.HTTPException):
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
