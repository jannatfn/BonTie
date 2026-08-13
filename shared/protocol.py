"""
shared/protocol.py

BonTie Application-Layer Protocol
==================================

TCP gives us a reliable, ordered *byte stream* between two connected
endpoints -- it has no concept of "messages". If we just call
`socket.send(json_bytes)` on one side and `socket.recv(4096)` on the other,
there is NO guarantee that one send() lines up with one recv(). TCP is free
to split one send() into several recv() calls, or coalesce several small
send() calls into a single recv(). This is called "TCP stream fragmentation
/ coalescing" and it is the single most common source of bugs in naive
socket chat programs.

BonTie solves this with **NDJSON framing** (Newline-Delimited JSON):

    * Every application message is a single JSON object, serialized to a
      string, with NO embedded newline characters.
    * Every serialized message is terminated with exactly one '\n'.
    * The receiver keeps an internal buffer, appends raw bytes from
      recv() to it, and only processes a message once a '\n' has been
      seen -- everything before the newline is one complete JSON object;
      everything after stays buffered for the next message.

This makes '\n' our message delimiter/frame boundary, so we never care how
the OS chose to chunk the underlying TCP segments.

Every packet has a mandatory "type" field. This module defines every packet
type BonTie supports, and provides small helper functions to build packets
consistently so the rest of the codebase doesn't hand-roll dictionaries.
"""

import time
import uuid


# ---------------------------------------------------------------------------
# Packet type constants
# ---------------------------------------------------------------------------
class PacketType:
    # Auth / session
    REGISTER = "register"
    REGISTER_RESPONSE = "register_response"
    LOGIN = "login"
    LOGIN_RESPONSE = "login_response"
    LOGOUT = "logout"

    # Messaging
    MESSAGE = "message"                        # public/broadcast chat
    PRIVATE_MESSAGE = "private_message"
    MESSAGE_DELIVERED = "message_delivered"    # ack: client -> server
    MESSAGE_READ = "message_read"              # ack: client -> server

    # Offline sync
    OFFLINE_SYNC = "offline_sync"               # server -> client (push pending)
    OFFLINE_SYNC_COMPLETE = "offline_sync_complete"

    # Rooms
    ROOM_CREATE = "room_create"
    ROOM_JOIN = "room_join"
    ROOM_JOIN_APPROVE = "room_join_approve"
    ROOM_JOIN_REJECT = "room_join_reject"
    ROOM_JOIN_REQUEST = "room_join_request"
    ROOM_LEAVE = "room_leave"
    ROOM_MESSAGE = "room_message"
    ROOM_LIST = "room_list"

    # Presence / social
    USER_STATUS = "user_status"
    USER_LIST = "user_list"
    TYPING = "typing"
    REACTION = "reaction"
    REPLY = "reply"

    # Admin / moderation
    KICK = "kick"
    BAN = "ban"
    UNBAN = "unban"
    ADMIN_REQUEST = "admin_request"
    ADMIN_RESPONSE = "admin_response"

    # Infra
    ERROR = "error"
    HEARTBEAT = "heartbeat"
    DISCONNECT = "disconnect"


# Delivery state machine for private messages.
class DeliveryState:
    SENT = "SENT"           # written to DB, not yet routed anywhere
    PENDING = "PENDING"     # recipient offline, stored for later sync
    DELIVERED = "DELIVERED"  # recipient's client has received it
    READ = "READ"           # recipient has opened/viewed it


def new_message_id() -> str:
    """
    Unique message IDs are the backbone of offline sync: they let the
    server and client agree on exactly which message an ack refers to,
    and let the server de-duplicate acks that arrive twice (e.g. because
    a client retried after a dropped connection).
    """
    return uuid.uuid4().hex


def timestamp() -> float:
    return time.time()


def make_packet(packet_type: str, **fields) -> dict:
    """Build a protocol packet dict. Always includes 'type' and 'ts'."""
    packet = {"type": packet_type, "ts": timestamp()}
    packet.update(fields)
    return packet


def error_packet(message: str, code: str = "error", in_reply_to: str = None) -> dict:
    pkt = make_packet(PacketType.ERROR, message=message, code=code)
    if in_reply_to:
        pkt["in_reply_to"] = in_reply_to
    return pkt


# ---------------------------------------------------------------------------
# Minimal schema validation
# ---------------------------------------------------------------------------
# Required fields per packet type coming FROM the client. The server uses
# this as a first line of defense before touching any business logic -- it
# never trusts the client for anything beyond "did you send the fields this
# packet type needs". Identity/role/permission fields are always resolved
# server-side from the authenticated session, never taken from the packet.
REQUIRED_CLIENT_FIELDS = {
    PacketType.REGISTER: {"username", "password"},
    PacketType.LOGIN: {"username", "password"},
    PacketType.LOGOUT: set(),
    PacketType.MESSAGE: {"text"},
    PacketType.PRIVATE_MESSAGE: {"to", "text"},
    PacketType.MESSAGE_DELIVERED: {"message_id"},
    PacketType.MESSAGE_READ: {"message_id"},
    PacketType.ROOM_CREATE: {"room_name"},
    PacketType.ROOM_JOIN: {"room_name"},
    PacketType.ROOM_JOIN_APPROVE: {"room_name", "username"},
    PacketType.ROOM_JOIN_REJECT: {"room_name", "username"},
    PacketType.ROOM_LEAVE: {"room_name"},
    PacketType.ROOM_MESSAGE: {"room_name", "text"},
    PacketType.TYPING: {"target"},
    PacketType.REACTION: {"message_id", "emoji"},
    PacketType.REPLY: {"to", "text", "reply_to_message_id"},
    PacketType.KICK: {"username"},
    PacketType.BAN: {"username"},
    PacketType.UNBAN: {"username"},
    PacketType.ADMIN_REQUEST: {"action"},
    PacketType.HEARTBEAT: set(),
    PacketType.DISCONNECT: set(),
}


class ProtocolError(Exception):
    """Raised when an incoming packet is malformed or missing fields."""


def validate_client_packet(packet: dict) -> str:
    """
    Validate a decoded packet dict sent BY a client TO the server.
    Returns the packet type on success, raises ProtocolError on failure.
    """
    if not isinstance(packet, dict):
        raise ProtocolError("Packet must be a JSON object")

    packet_type = packet.get("type")
    if not packet_type or not isinstance(packet_type, str):
        raise ProtocolError("Packet missing 'type' field")

    required = REQUIRED_CLIENT_FIELDS.get(packet_type)
    if required is None:
        raise ProtocolError(f"Unknown packet type: {packet_type}")

    missing = [f for f in required if f not in packet]
    if missing:
        raise ProtocolError(
            f"Packet '{packet_type}' missing required field(s): {missing}"
        )

    return packet_type
