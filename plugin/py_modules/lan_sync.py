"""Opt-in local Wi-Fi (LAN) profile sync for Continue? (PC <-> Steam Deck).

Zero cloud servers, zero accounts, zero background ports until the user explicitly
starts a temporary sharing session (default TTL: 180s, single-use transfer, max 5
PIN attempts). Uses HMAC-SHA256 challenge-response over a 6-digit PIN so the PIN
itself is never sent over the network. Only private/loopback/link-local IPv4 peers
are accepted on both client and server. Transfers only portable Resume Notes and
Card Layouts produced by profile_sync.export_profile() (no SteamIDs, secrets, or paths).
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import profile_sync

PROTOCOL = "continue-lan-v1"
DISCOVERY_MAGIC = "continue-lan-discover-v1"
DISCOVERY_PORT = 47893
DEFAULT_TTL_SECONDS = 180
MAX_PIN_ATTEMPTS = 5
NONCE_TTL_SECONDS = 30.0
MAX_ACTIVE_NONCES = 32
MAX_CHALLENGE_BYTES = 4096
MAX_REQUEST_BYTES = 4096
MAX_RESPONSE_BYTES = profile_sync.MAX_PROFILE_BYTES + 8192
MAX_DISCOVERED_PEERS = 16

_PIN_DIGITS_RE = re.compile(r"^\d{6}$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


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


def _compute_proof(pin: str, nonce: str) -> str:
    return hmac.new(pin.encode("ascii"), nonce.encode("ascii"), "sha256").hexdigest()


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
    """Ephemeral, PIN-authenticated local HTTP server for one profile export."""

    def __init__(
        self,
        data_dir: Union[str, os.PathLike],
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        bind_host: str = "0.0.0.0",
        display_host: Optional[str] = None,
        advertise: bool = True,
        discovery_port: int = DISCOVERY_PORT,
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
        self.snapshot = profile_sync.export_profile(self.data_dir)
        self.snapshot_bytes = _canonical_json_bytes(self.snapshot)
        self.sha256 = hashlib.sha256(self.snapshot_bytes).hexdigest()
        self.pin = f"{secrets.randbelow(1_000_000):06d}"
        self.notes_count = len(self.snapshot.get("resume_notes") or {})
        self.layouts_count = len(self.snapshot.get("card_layout") or {})

        self._lock = threading.Lock()
        self._nonces: Dict[str, float] = {}
        self._failed_attempts = 0
        self._locked = False
        self._transferred = False
        self._closed = False
        self._expires_at = time.monotonic() + self.ttl_seconds

        session = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 5

            def setup(self):
                self.request.settimeout(self.timeout)
                super().setup()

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
                if self.path != "/continue-lan/v1/challenge":
                    self._send_json(404, {"ok": False, "error": "not_found"})
                    return
                nonce, err = session._issue_nonce()
                if err:
                    self._send_json(403, {"ok": False, "error": err})
                    return
                self._send_json(200, {"ok": True, "protocol": PROTOCOL, "nonce": nonce})

            def do_POST(self):
                if not self._check_peer():
                    return
                if self.path != "/continue-lan/v1/profile":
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
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                except (OSError, UnicodeDecodeError, ValueError):
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                if not isinstance(body, dict):
                    self._send_json(400, {"ok": False, "error": "bad_request"})
                    return
                nonce = body.get("nonce")
                proof = body.get("proof")
                preview = bool(body.get("preview", True))
                exp_sha = body.get("expected_sha256")
                code, reply, close_after = session._verify_and_serve(nonce, proof, preview, exp_sha)
                self._send_json(code, reply)
                if close_after:
                    threading.Thread(target=session._delayed_close, daemon=True).start()

        self._server = ThreadingHTTPServer((bind_host, 0), _Handler)
        self._server.daemon_threads = True
        self.port = int(self._server.server_port)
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
                    reply = json.dumps({
                        "magic": DISCOVERY_MAGIC,
                        "protocol": PROTOCOL,
                        "address": self.address,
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

    def _issue_nonce(self) -> Tuple[Optional[str], Optional[str]]:
        now = time.monotonic()
        with self._lock:
            if self._closed or now >= self._expires_at:
                return None, "expired"
            if self._locked:
                return None, "locked"
            if self._transferred:
                return None, "expired"
            self._nonces = {k: exp for k, exp in self._nonces.items() if exp > now}
            if len(self._nonces) >= MAX_ACTIVE_NONCES:
                oldest = min(self._nonces, key=self._nonces.get)
                self._nonces.pop(oldest, None)
            nonce = secrets.token_hex(16)
            self._nonces[nonce] = now + NONCE_TTL_SECONDS
            return nonce, None

    def _verify_and_serve(
        self, nonce: Any, proof: Any, preview: bool, expected_sha256: Any = None
    ) -> Tuple[int, Dict[str, Any], bool]:
        now = time.monotonic()
        with self._lock:
            if self._closed or now >= self._expires_at or self._transferred:
                return 403, {"ok": False, "error": "expired"}, False
            if self._locked:
                return 403, {"ok": False, "error": "locked"}, True
            if not isinstance(nonce, str) or not isinstance(proof, str):
                return 400, {"ok": False, "error": "bad_request"}, False
            exp = self._nonces.pop(nonce, None)
            if exp is None or exp < now:
                return 403, {"ok": False, "error": "expired"}, False
            expected = _compute_proof(self.pin, nonce)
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
            return 200, {
                "ok": True,
                "protocol": PROTOCOL,
                "profile": self.snapshot,
                "sha256": self.sha256,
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

    Validates every returned address strictly as private/loopback/link-local IPv4:port.
    Never raises; returns [] if no peers respond or UDP is unavailable.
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
    """Fetch a PIN-authenticated profile from a local LAN peer and preview/import it."""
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

    # Step 1: fetch single-use nonce challenge
    try:
        req_c = urllib.request.Request(f"{base_url}/continue-lan/v1/challenge", method="GET")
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
    proof = _compute_proof(clean_pin, nonce)

    # Step 2: submit HMAC proof and receive profile snapshot
    req_body: Dict[str, Any] = {"nonce": nonce, "proof": proof, "preview": bool(dry_run)}
    if expected_sha256 is not None:
        req_body["expected_sha256"] = expected_sha256.lower()
    payload_bytes = json.dumps(req_body).encode("utf-8")
    try:
        req_p = urllib.request.Request(
            f"{base_url}/continue-lan/v1/profile",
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

    if not isinstance(p_data, dict) or not p_data.get("ok") or not isinstance(p_data.get("profile"), dict):
        return {"ok": False, "error": "import_failed"}

    profile = p_data["profile"]
    computed_sha = hashlib.sha256(_canonical_json_bytes(profile)).hexdigest()
    claimed_sha = p_data.get("sha256")
    if isinstance(claimed_sha, str) and claimed_sha.lower() != computed_sha:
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
