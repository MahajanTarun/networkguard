"""A minimal DNS lookup, to test what devices really get."""

import secrets
import socket
import struct


def lookup(
    name: str, server: str, port: int, timeout: float = 5.0, tcp: bool = False
) -> list[str] | None:
    """IPv4 addresses for a name, [] if there are none, or None if the server did not answer."""
    number = secrets.randbelow(65536)
    question = b"".join(bytes([len(part)]) + part.encode("ascii") for part in name.split("."))
    query = struct.pack(">6H", number, 0x0100, 1, 0, 0, 0) + question + b"\0\0\x01\0\x01"
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        try:
            sock.connect((server, port))
            if tcp:
                sock.sendall(struct.pack(">H", len(query)) + query)
                length = struct.unpack(">H", _exactly(sock, 2))[0]
                return _addresses(_exactly(sock, length), len(query))
            sock.send(query)
            while True:
                reply = sock.recv(4096)
                if len(reply) >= 12 and reply[:2] == query[:2]:
                    return _addresses(reply, len(query))
        except (OSError, struct.error, IndexError):
            return None


def _exactly(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        if not (part := sock.recv(size - len(data))):
            raise OSError("connection closed early")
        data += part
    return data


def _addresses(reply: bytes, position: int) -> list[str]:
    found = []
    for _ in range(struct.unpack(">H", reply[6:8])[0]):
        while reply[position] and reply[position] < 0xC0:  # skip the name
            position += reply[position] + 1
        position += 2 if reply[position] else 1
        kind, _, _, length = struct.unpack(">HHIH", reply[position : position + 10])
        position += 10
        if kind == 1:
            found.append(socket.inet_ntoa(reply[position : position + 4]))
        position += length
    return found


def is_blocked(addresses: list[str] | None) -> bool:
    return addresses == ["0.0.0.0"]
