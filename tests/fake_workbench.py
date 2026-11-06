"""A minimal fake Workbench Net API server for tests (same wire format)."""

from __future__ import annotations

import json
import socket
import struct
import threading


def _read_pstring(buf: bytes, pos: int) -> tuple[str, int]:
    (n,) = struct.unpack_from("<i", buf, pos)
    return buf[pos + 4 : pos + 4 + n].decode(), pos + 4 + n


def _pstring(s: str) -> bytes:
    raw = s.encode()
    return struct.pack("<i", len(raw)) + raw


class FakeWorkbench:
    """handlers: {APIFunc: callable(params) -> dict | str (str = error status)}."""

    def __init__(self, handlers: dict):
        self.handlers = handlers
        self.requests: list[tuple[str, str, dict]] = []  # (client id, content type, payload)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                data = b""
                while chunk := conn.recv(65536):
                    data += chunk
                (version,) = struct.unpack_from("<i", data, 0)
                client, pos = _read_pstring(data, 4)
                ctype, pos = _read_pstring(data, pos)
                payload, _ = _read_pstring(data, pos)
                params = json.loads(payload)
                self.requests.append((client, ctype, params))
                fn = self.handlers.get(params["APIFunc"])
                if fn is None:
                    conn.sendall(_pstring(f"Error: not existing Net API function {params['APIFunc']}"))
                    continue
                result = fn(params)
                if isinstance(result, str):
                    conn.sendall(_pstring(result))
                else:
                    conn.sendall(_pstring("Ok") + _pstring(json.dumps(result)))

    def close(self) -> None:
        self.sock.close()
