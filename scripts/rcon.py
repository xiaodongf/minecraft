#!/usr/bin/env python3
"""Minimal zero-dependency Source RCON client for local PaperMC administration."""

from __future__ import annotations

import os
import socket
import struct
import sys
from pathlib import Path


SERVERDATA_AUTH = 3
SERVERDATA_AUTH_RESPONSE = 2
SERVERDATA_EXECCOMMAND = 2
SERVERDATA_RESPONSE_VALUE = 0


def load_env(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def _pack_packet(req_id: int, pkt_type: int, payload: str) -> bytes:
    body = struct.pack("<ii", req_id, pkt_type) + payload.encode("utf-8") + b"\x00\x00"
    return struct.pack("<i", len(body)) + body


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < count:
        chunk = sock.recv(count - len(chunks))
        if not chunk:
            raise ConnectionError("RCON connection closed unexpectedly")
        chunks.extend(chunk)
    return bytes(chunks)


def _read_packet(sock: socket.socket) -> tuple[int, int, str]:
    (length,) = struct.unpack("<i", _recv_exact(sock, 4))
    data = _recv_exact(sock, length)
    req_id, pkt_type = struct.unpack("<ii", data[:8])
    payload = data[8:-2].decode("utf-8", errors="replace")
    return req_id, pkt_type, payload


def send_rcon(host: str, port: int, password: str, command: str, timeout: float = 3.0) -> str:
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        # Authenticate
        sock.sendall(_pack_packet(1, SERVERDATA_AUTH, password))
        req_id, pkt_type, _ = _read_packet(sock)
        # Some servers send an empty RESPONSE_VALUE before AUTH_RESPONSE
        if pkt_type == SERVERDATA_RESPONSE_VALUE:
            req_id, pkt_type, _ = _read_packet(sock)
        if req_id == -1:
            raise PermissionError("RCON authentication failed (check RCON_PASSWORD)")

        # Send command
        sock.sendall(_pack_packet(2, SERVERDATA_EXECCOMMAND, command))
        _, _, response = _read_packet(sock)
        return response


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: rcon.py <minecraft command...>", file=sys.stderr)
        return 2

    repo_root = Path(__file__).resolve().parent.parent
    env_vals = load_env(repo_root / ".env")
    host = os.environ.get("RCON_HOST", env_vals.get("RCON_HOST", "127.0.0.1"))
    port = int(os.environ.get("RCON_PORT", env_vals.get("RCON_PORT", "25575")))
    password = os.environ.get("RCON_PASSWORD", env_vals.get("RCON_PASSWORD", ""))

    if not password:
        print("Error: RCON_PASSWORD is not set in .env", file=sys.stderr)
        return 1

    command = " ".join(sys.argv[1:])
    try:
        output = send_rcon(host, port, password, command)
    except (OSError, ConnectionError, PermissionError) as exc:
        print(f"RCON error: {exc}", file=sys.stderr)
        return 1

    if output:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
