"""Client for the Workbench Net API (TCP, default 127.0.0.1:5775).

Wire format (one TCP connection per call; the client closes its write side
after sending):

    request : int32LE protocol version (1), pstring client id,
              pstring content type ("JsonRPC"), pstring JSON payload
              (the payload holds the call parameters plus "APIFunc")
    response: pstring status ("Ok", or an error message), pstring JSON payload

pstring = int32LE byte length + UTF-8 bytes.

This client never launches, restarts or kills Workbench: it only reports.
"""

from __future__ import annotations

import json
import socket
import struct
from dataclasses import dataclass

PROTOCOL_VERSION = 1
CONTENT_TYPE = "JsonRPC"
CLIENT_ID = "EnfusionPy"
CONNECT_TIMEOUT = 5.0


class WorkbenchError(Exception):
    """Base class for Net API failures."""


class WorkbenchUnavailable(WorkbenchError):
    """Nothing listens on the Net API port (Workbench closed, or Net API disabled)."""


class WorkbenchTimeout(WorkbenchError):
    """Workbench accepted the connection but did not answer in time."""


class WorkbenchApiError(WorkbenchError):
    """Workbench answered with a status other than "Ok"."""

    @property
    def missing_function(self) -> bool:
        """True when the called function does not exist (handler scripts not compiled)."""
        return "not existing" in str(self).lower()


class ProtocolError(WorkbenchError):
    """The response could not be decoded."""


def _pstring(s: str) -> bytes:
    raw = s.encode("utf-8")
    return struct.pack("<i", len(raw)) + raw


def encode_request(api_func: str, params: dict | None = None, client_id: str = CLIENT_ID) -> bytes:
    payload = json.dumps({**(params or {}), "APIFunc": api_func})
    return struct.pack("<i", PROTOCOL_VERSION) + _pstring(client_id) + _pstring(CONTENT_TYPE) + _pstring(payload)


def _read_pstring(buf: bytes, pos: int) -> tuple[str, int]:
    if len(buf) < pos + 4:
        raise ProtocolError(f"response truncated at offset {pos}")
    (n,) = struct.unpack_from("<i", buf, pos)
    if n < 0 or len(buf) < pos + 4 + n:
        raise ProtocolError(f"bad string length {n} at offset {pos}")
    return buf[pos + 4 : pos + 4 + n].decode("utf-8", "replace"), pos + 4 + n


def decode_response(buf: bytes) -> dict:
    if not buf:
        return {}
    status, pos = _read_pstring(buf, 0)
    if status != "Ok":
        raise WorkbenchApiError(status)
    if pos >= len(buf):
        return {}
    payload, _ = _read_pstring(buf, pos)
    if not payload:
        return {}
    try:
        data = json.loads(payload)
    except ValueError as e:
        raise ProtocolError(f"invalid JSON payload: {payload[:200]}") from e
    return data if isinstance(data, dict) else {"result": data}


def _clean(value):
    """Drop the empty strings Enforce's JSON writer puts between objects of an array."""
    if isinstance(value, list):
        return [_clean(v) for v in value if not (v == "" and any(isinstance(x, dict) for x in value))]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class NetApi:
    host: str = "127.0.0.1"
    port: int = 5775

    def call(self, api_func: str, params: dict | None = None, timeout: float = 10.0) -> dict:
        """Send one request and return the decoded JSON payload (`timeout` = wait for the answer)."""
        request = encode_request(api_func, params)
        try:
            # Windows takes about 2 s to refuse a connection to a closed port: keep the
            # connection phase apart so that a closed Workbench is not reported as a timeout.
            sock = socket.create_connection((self.host, self.port), timeout=CONNECT_TIMEOUT)
        except (ConnectionRefusedError, TimeoutError, socket.timeout) as e:
            raise WorkbenchUnavailable(
                f"Nothing answers on {self.host}:{self.port}: Workbench is closed or its Net API is disabled "
                "(File > Options > General > Net API)."
            ) from e
        except OSError as e:
            raise WorkbenchError(f"Connection error: {e}") from e
        try:
            with sock:
                sock.settimeout(timeout)
                sock.sendall(request)
                sock.shutdown(socket.SHUT_WR)
                chunks = []
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
        except (TimeoutError, socket.timeout) as e:
            raise WorkbenchTimeout(
                f'Workbench did not answer "{api_func}" within {timeout:g} s. It is probably waiting for an '
                "answer in a dialog (save changes?, script authorization...): look at the Workbench window."
            ) from e
        except OSError as e:
            raise WorkbenchError(f"Connection error: {e}") from e
        return _clean(decode_response(b"".join(chunks)))

    def handler(self, api_func: str, params: dict | None = None, timeout: float = 15.0) -> dict:
        """Call an GDC_EnfusionMCP handler script: they report failures as {"status": "error", "message": ...}
        inside an "Ok" answer, which this turns into WorkbenchApiError."""
        res = self.call(api_func, params, timeout)
        if str(res.get("status", "")).lower() == "error":
            raise WorkbenchApiError(res.get("message") or f"{api_func} failed")
        return res
