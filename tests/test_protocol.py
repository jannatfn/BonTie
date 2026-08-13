import pytest

from shared.protocol import (
    PacketType,
    ProtocolError,
    make_packet,
    new_message_id,
    validate_client_packet,
)


def test_make_packet_includes_type_and_timestamp():
    pkt = make_packet(PacketType.MESSAGE, text="hi")
    assert pkt["type"] == PacketType.MESSAGE
    assert "ts" in pkt
    assert pkt["text"] == "hi"


def test_new_message_id_is_unique():
    ids = {new_message_id() for _ in range(1000)}
    assert len(ids) == 1000


def test_validate_client_packet_accepts_valid_login():
    pkt = {"type": "login", "username": "alice", "password": "secret123"}
    assert validate_client_packet(pkt) == "login"


def test_validate_client_packet_rejects_missing_field():
    pkt = {"type": "login", "username": "alice"}
    with pytest.raises(ProtocolError):
        validate_client_packet(pkt)


def test_validate_client_packet_rejects_unknown_type():
    pkt = {"type": "not_a_real_type"}
    with pytest.raises(ProtocolError):
        validate_client_packet(pkt)


def test_validate_client_packet_rejects_non_dict():
    with pytest.raises(ProtocolError):
        validate_client_packet(["not", "a", "dict"])


def test_validate_client_packet_rejects_missing_type():
    with pytest.raises(ProtocolError):
        validate_client_packet({"username": "alice"})
