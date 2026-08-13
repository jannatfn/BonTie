"""
tests/test_packet_framing.py

Verifies NDJSON framing handles the three ways TCP can chunk a stream:
partial messages, multiple messages in one chunk, and messages split
exactly across a chunk boundary.
"""

import pytest

from shared.packet import RecvBuffer, encode_packet
from shared.protocol import ProtocolError


def test_encode_packet_ends_with_newline():
    data = encode_packet({"type": "heartbeat"})
    assert data.endswith(b"\n")
    assert data.count(b"\n") == 1


def test_single_complete_message():
    buf = RecvBuffer()
    packets = buf.feed(encode_packet({"type": "heartbeat"}))
    assert len(packets) == 1
    assert packets[0]["type"] == "heartbeat"


def test_partial_message_then_completion():
    buf = RecvBuffer()
    full = encode_packet({"type": "message", "text": "hello"})
    part1, part2 = full[:5], full[5:]

    packets = buf.feed(part1)
    assert packets == []  # not a full line yet

    packets = buf.feed(part2)
    assert len(packets) == 1
    assert packets[0]["text"] == "hello"


def test_multiple_messages_in_one_chunk():
    buf = RecvBuffer()
    chunk = encode_packet({"type": "a"}) + encode_packet({"type": "b"}) + encode_packet({"type": "c"})
    packets = buf.feed(chunk)
    assert [p["type"] for p in packets] == ["a", "b", "c"]


def test_message_split_exactly_at_boundary():
    buf = RecvBuffer()
    msg1 = encode_packet({"type": "one"})
    msg2 = encode_packet({"type": "two"})
    combined = msg1 + msg2
    # split right at the boundary between the two messages
    split_point = len(msg1)
    packets = buf.feed(combined[:split_point])
    assert [p["type"] for p in packets] == ["one"]
    packets = buf.feed(combined[split_point:])
    assert [p["type"] for p in packets] == ["two"]


def test_invalid_json_raises_protocol_error():
    buf = RecvBuffer()
    with pytest.raises(ProtocolError):
        buf.feed(b"{not valid json}\n")


def test_empty_feed_returns_empty_list():
    buf = RecvBuffer()
    assert buf.feed(b"") == []
