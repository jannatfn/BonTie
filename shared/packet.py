"""
shared/packet.py

Low-level NDJSON framing over a raw TCP socket.

This is the ONLY place in BonTie that touches socket.send()/recv()
directly for application messages. Both server and client route all
their traffic through `send_packet()` and `RecvBuffer.feed()` so the
framing logic is written once and tested once.
"""

import json
import socket

from shared.config import MAX_MESSAGE_BYTES
from shared.protocol import ProtocolError


def encode_packet(packet: dict) -> bytes:
    """
    Serialize a dict to a single NDJSON line.

    `separators=(",", ":")` keeps the JSON compact (no embedded newlines,
    smaller on the wire). `ensure_ascii=True` keeps the payload plain
    ASCII bytes regardless of unicode content, which sidesteps any
    encoding ambiguity on either end.
    """
    line = json.dumps(packet, separators=(",", ":"), ensure_ascii=True)
    return (line + "\n").encode("utf-8")


def send_packet(sock: socket.socket, packet: dict) -> None:
    """
    Send one complete application packet.

    sock.sendall() is used (not sock.send()) because a single send() call
    is NOT guaranteed to transmit the entire buffer on a TCP socket --
    sendall() loops internally until every byte is queued or an error
    occurs. This is a common source of "my chat drops random characters"
    bugs when people use send() directly.
    """
    data = encode_packet(packet)
    if len(data) > MAX_MESSAGE_BYTES:
        raise ProtocolError("Outgoing packet exceeds MAX_MESSAGE_BYTES")
    sock.sendall(data)


class RecvBuffer:
    """
    Accumulates raw bytes from repeated recv() calls and yields complete,
    parsed JSON packets as soon as a full line ('\n'-terminated) is
    available.

    Why this exists: recv() may return:
      - less than one full message (partial JSON) -- must wait for more.
      - exactly one full message.
      - more than one full message concatenated together.
      - a message split right across a recv() boundary.

    A naive `json.loads(sock.recv(4096))` will crash or corrupt data in
    all but the lucky middle case. RecvBuffer makes framing correct
    regardless of how the OS chooses to chunk the stream.
    """

    def __init__(self):
        self._buffer = bytearray()

    def feed(self, raw_bytes: bytes):
        """
        Add newly-received bytes to the internal buffer and return a list
        of fully-parsed packet dicts extracted from it (zero or more).

        Raises ProtocolError if a line is not valid JSON, or if the
        buffer grows past MAX_MESSAGE_BYTES without a newline (protects
        against a client that never sends '\n', which would otherwise
        grow this buffer forever).
        """
        if not raw_bytes:
            return []

        self._buffer.extend(raw_bytes)

        if len(self._buffer) > MAX_MESSAGE_BYTES and b"\n" not in self._buffer:
            raise ProtocolError("Incoming message exceeds MAX_MESSAGE_BYTES "
                                 "without a frame delimiter")

        packets = []
        while True:
            newline_index = self._buffer.find(b"\n")
            if newline_index == -1:
                break  # no full line yet, wait for more bytes

            line = bytes(self._buffer[:newline_index])
            # drop the line + delimiter from the buffer
            del self._buffer[: newline_index + 1]

            if not line.strip():
                continue  # ignore stray blank lines (e.g. keepalive noise)

            try:
                packet = json.loads(line.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ProtocolError(f"Invalid JSON line: {exc}") from exc

            packets.append(packet)

        return packets
