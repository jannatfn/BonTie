"""
server/client_handler.py

One ClientHandler instance runs in its own thread per connected TCP
socket ("one handler thread per client" as required by the spec). It
owns:

    * the raw socket + its RecvBuffer (NDJSON framing)
    * the authenticated identity for this connection, once logged in
      (ClientSession) -- this is the server's single source of truth
      for "who is this" and "what role do they have". The client
      cannot override it: every packet handler below reads identity
      off `self.session`, never off the incoming packet.

The handler dispatches each incoming packet by "type" to a small
`_handle_xxx` method. All shared state (registry of connected users,
rooms, DB-backed managers) lives on the ServerState object it's given,
guarded by ServerState.lock where needed.
"""

import socket
import threading

from shared.packet import RecvBuffer, send_packet
from shared.protocol import (
    DeliveryState,
    PacketType,
    ProtocolError,
    error_packet,
    make_packet,
    new_message_id,
    validate_client_packet,
)
from shared.security import ValidationError, validate_message_text
from shared.utils import get_logger

logger = get_logger("client_handler")


class ClientSession:
    """Server-authoritative identity/state for one connected socket."""

    def __init__(self):
        self.username = None
        self.role = None
        self.authenticated = False

    def is_authenticated(self) -> bool:
        return self.authenticated

    def login_as(self, username: str, role: str):
        self.username = username
        self.role = role
        self.authenticated = True


class ClientHandler(threading.Thread):
    def __init__(self, conn: socket.socket, addr, server_state):
        super().__init__(daemon=True)
        self.conn = conn
        self.addr = addr
        self.state = server_state  # ServerState (see server_main.py)
        self.recv_buffer = RecvBuffer()
        self.session = ClientSession()
        self._running = True

    # -- Thread entry point -------------------------------------------------

    def run(self):
        logger.info(f"Connection opened: {self.addr}")
        try:
            while self._running:
                try:
                    raw = self.conn.recv(4096)
                except (ConnectionResetError, OSError):
                    break
                if not raw:
                    break  # peer closed the connection

                try:
                    packets = self.recv_buffer.feed(raw)
                except ProtocolError as exc:
                    self._send_error(str(exc), code="framing_error")
                    break

                for packet in packets:
                    self._dispatch(packet)
        finally:
            self._on_disconnect()

    def _dispatch(self, packet: dict):
        try:
            packet_type = validate_client_packet(packet)
        except ProtocolError as exc:
            self._send_error(str(exc), code="protocol_error")
            return

        handler_name = f"_handle_{packet_type}"
        handler = getattr(self, handler_name, None)

        if packet_type not in (PacketType.REGISTER, PacketType.LOGIN,
                                PacketType.HEARTBEAT) and not self.session.is_authenticated():
            self._send_error("You must log in first", code="not_authenticated")
            return

        if handler is None:
            self._send_error(f"Unsupported packet type: {packet_type}", code="unsupported")
            return

        try:
            handler(packet)
        except Exception as exc:  # noqa: BLE001 - last line of defense per packet
            logger.exception(f"Error handling '{packet_type}' from {self.addr}: {exc}")
            self._send_error("Internal server error while processing your request",
                              code="internal_error")

    # -- Outgoing helpers -----------------------------------------------

    def send(self, packet: dict):
        try:
            send_packet(self.conn, packet)
        except (BrokenPipeError, ConnectionResetError, OSError):
            self._running = False

    def _send_error(self, message: str, code: str = "error"):
        self.send(error_packet(message, code=code))

    # -- Auth -------------------------------------------------------------

    def _handle_register(self, packet: dict):
        try:
            info = self.state.auth.register(packet["username"], packet["password"])
            self.send(make_packet(PacketType.REGISTER_RESPONSE, success=True,
                                   username=info["username"]))
        except Exception as exc:
            self.send(make_packet(PacketType.REGISTER_RESPONSE, success=False,
                                   message=str(exc)))

    def _handle_login(self, packet: dict):
        if self.session.is_authenticated():
            self._send_error("Already logged in")
            return
        try:
            info = self.state.auth.login(packet["username"], packet["password"])
        except Exception as exc:
            self.send(make_packet(PacketType.LOGIN_RESPONSE, success=False,
                                   message=str(exc)))
            return

        username, role = info["username"], info["role"]

        # Prevent the same account from being logged in from two sockets
        # at once, which would make "who is online" and delivery
        # ambiguous.
        if self.state.is_online(username):
            self.send(make_packet(PacketType.LOGIN_RESPONSE, success=False,
                                   message="This account is already logged in elsewhere"))
            return

        self.session.login_as(username, role)
        self.state.register_connection(username, self)

        self.send(make_packet(PacketType.LOGIN_RESPONSE, success=True,
                               username=username, role=role))

        # Give the newly logged-in client the current state immediately.
        # Previously these packets were only broadcast after a presence
        # change, so a dashboard opened later could appear empty.
        self.send(make_packet(PacketType.USER_LIST, users=self.state.online_users()))
        self.state.send_room_list(self)

        # Offline sync: push any pending private messages now.
        sync_packets = self.state.offline_sync.build_sync_packets(username)
        for pkt in sync_packets:
            self.send(pkt)

        # Broadcast presence + updated user list to everyone else.
        self.state.broadcast_user_status(username, "online", exclude=None)
        self.state.broadcast_user_list()
        logger.info(f"{username} ({role}) is now online from {self.addr}")

    def _handle_logout(self, packet: dict):
        self._running = False  # triggers _on_disconnect via run() loop exit

    def _handle_heartbeat(self, packet: dict):
        self.send(make_packet(PacketType.HEARTBEAT))

    # -- Public chat --------------------------------------------------------

    def _handle_message(self, packet: dict):
        try:
            text = validate_message_text(packet["text"])
        except ValidationError as exc:
            self._send_error(str(exc))
            return
        msg = self.state.messages.store_public_message(self.session.username, text)
        out = make_packet(PacketType.MESSAGE, message_id=msg["message_id"],
                           sender=msg["sender"], text=msg["text"])
        self.state.broadcast(out)

    # -- Private chat -----------------------------------------------------

    def _handle_private_message(self, packet: dict):
        recipient = packet["to"]
        try:
            text = validate_message_text(packet["text"])
        except ValidationError as exc:
            self._send_error(str(exc))
            return

        if recipient == self.session.username:
            self._send_error("You cannot message yourself")
            return

        if not self.state.user_exists(recipient):
            self._send_error(f"User '{recipient}' does not exist")
            return

        recipient_handler = self.state.get_connection(recipient)
        recipient_online = recipient_handler is not None

        msg = self.state.messages.store_private_message(
            sender=self.session.username,
            recipient=recipient,
            text=text,
            recipient_online=recipient_online,
        )

        # Ack to sender immediately with the assigned state, so the UI can
        # render "Sent" (or "Delivered" if recipient is online) right away.
        self.send(make_packet(
            PacketType.PRIVATE_MESSAGE, message_id=msg["message_id"],
            sender=msg["sender"], to=recipient, text=msg["text"],
            state=msg["state"], echo=True,
        ))

        if recipient_online:
            recipient_handler.send(make_packet(
                PacketType.PRIVATE_MESSAGE, message_id=msg["message_id"],
                sender=msg["sender"], to=recipient, text=msg["text"],
                state=DeliveryState.DELIVERED,
            ))

    def _handle_message_delivered(self, packet: dict):
        message_id = packet["message_id"]
        updated = self.state.messages.mark_delivered(message_id, self.session.username)
        if updated:
            self._notify_sender_of_state(message_id, DeliveryState.DELIVERED)

    def _handle_message_read(self, packet: dict):
        message_id = packet["message_id"]
        updated = self.state.messages.mark_read(message_id, self.session.username)
        if updated:
            self._notify_sender_of_state(message_id, DeliveryState.READ)

    def _notify_sender_of_state(self, message_id: str, state: str):
        row = self.state.db.query_one(
            "SELECT sender FROM messages WHERE message_id = ?", (message_id,)
        )
        if row is None:
            return
        sender_handler = self.state.get_connection(row["sender"])
        if sender_handler:
            sender_handler.send(make_packet(
                PacketType.MESSAGE_DELIVERED if state == DeliveryState.DELIVERED
                else PacketType.MESSAGE_READ,
                message_id=message_id, state=state,
            ))

    # -- Rooms --------------------------------------------------------------

    def _handle_room_create(self, packet: dict):
        try:
            room_name = self.state.rooms.create_room(packet["room_name"], self.session.username)
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_create",
                                   success=True, room_name=room_name))
            self.state.broadcast_room_list()
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_create",
                                   success=False, message=str(exc)))

    def _handle_room_join(self, packet: dict):
        room_name = packet["room_name"]
        try:
            status = self.state.rooms.request_join(room_name, self.session.username)
            if status == "member":
                history = self.state.messages.get_room_history(room_name)
                self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join",
                                       success=True, room_name=room_name, history=history,
                                       joined=True))
                return
            if status == "pending":
                self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join",
                                       success=True, room_name=room_name, pending=True,
                                       message="Your join request is already pending."))
                return

            room = next((r for r in self.state.rooms.list_rooms() if r["room_name"] == room_name), None)
            creator = room["created_by"] if room else None
            creator_handler = self.state.get_connection(creator) if creator else None
            if creator_handler:
                creator_handler.send(make_packet(
                    PacketType.ROOM_JOIN_REQUEST, room_name=room_name,
                    username=self.session.username,
                ))
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join",
                                   success=True, room_name=room_name, pending=True,
                                   message="Join request sent. The room creator must approve you."))
            self.state.broadcast_room_list()
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join",
                                   success=False, message=str(exc)))

    def _handle_room_join_approve(self, packet: dict):
        room_name, username = packet["room_name"], packet["username"]
        try:
            self.state.rooms.approve_request(room_name, username, self.session.username)
            history = self.state.messages.get_room_history(room_name)
            target = self.state.get_connection(username)
            if target:
                target.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join_approved",
                                        success=True, room_name=room_name, history=history,
                                        message=f"Your request to join #{room_name} was approved."))
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_request_update",
                                   success=True, room_name=room_name, username=username,
                                   decision="approved"))
            self.state.broadcast_room_list()
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_request_update",
                                   success=False, message=str(exc)))

    def _handle_room_join_reject(self, packet: dict):
        room_name, username = packet["room_name"], packet["username"]
        try:
            self.state.rooms.reject_request(room_name, username, self.session.username)
            target = self.state.get_connection(username)
            if target:
                target.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_join_rejected",
                                        success=False, room_name=room_name,
                                        message=f"Your request to join #{room_name} was rejected by the room creator."))
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_request_update",
                                   success=True, room_name=room_name, username=username,
                                   decision="rejected"))
            self.state.broadcast_room_list()
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_request_update",
                                   success=False, message=str(exc)))

    def _handle_room_leave(self, packet: dict):
        self.state.rooms.leave_room(packet["room_name"], self.session.username)
        self.send(make_packet(PacketType.ADMIN_RESPONSE, action="room_leave",
                               success=True, room_name=packet["room_name"]))
        self.state.broadcast_room_list()

    def _handle_room_message(self, packet: dict):
        room_name = packet["room_name"]
        if not self.state.rooms.is_member(room_name, self.session.username):
            self._send_error("You are not a member of this room")
            return
        try:
            text = validate_message_text(packet["text"])
        except ValidationError as exc:
            self._send_error(str(exc))
            return

        msg = self.state.messages.store_room_message(room_name, self.session.username, text)
        out = make_packet(PacketType.ROOM_MESSAGE, message_id=msg["message_id"],
                           room_name=room_name, sender=msg["sender"], text=msg["text"])
        for member in self.state.rooms.get_members(room_name):
            handler = self.state.get_connection(member)
            if handler:
                handler.send(out)

    # -- Presence / social --------------------------------------------------

    def _handle_typing(self, packet: dict):
        target = packet["target"]  # username or room_name
        out = make_packet(PacketType.TYPING, sender=self.session.username, target=target)
        handler = self.state.get_connection(target)
        if handler:
            handler.send(out)
        elif self.state.rooms.room_exists(target):
            for member in self.state.rooms.get_members(target):
                if member == self.session.username:
                    continue
                member_handler = self.state.get_connection(member)
                if member_handler:
                    member_handler.send(out)

    def _handle_reaction(self, packet: dict):
        out = make_packet(PacketType.REACTION, message_id=packet["message_id"],
                           emoji=packet["emoji"], sender=self.session.username)
        row = self.state.db.query_one(
            "SELECT sender, recipient, scope FROM messages WHERE message_id = ?",
            (packet["message_id"],),
        )
        if row is None:
            return

        if row["scope"] == "public":
            self.state.broadcast(out)
            return

        if row["scope"] == "room" and row["recipient"]:
            for member in self.state.rooms.get_members(row["recipient"]):
                handler = self.state.get_connection(member)
                if handler:
                    handler.send(out)
            return

        targets = {row["sender"]}
        if row["scope"] == "private" and row["recipient"]:
            targets.add(row["recipient"])
        for target in targets:
            handler = self.state.get_connection(target)
            if handler:
                handler.send(out)

    def _handle_reply(self, packet: dict):
        # A reply is just a private message carrying reply_to_message_id.
        recipient = packet["to"]
        try:
            text = validate_message_text(packet["text"])
        except ValidationError as exc:
            self._send_error(str(exc))
            return
        if not self.state.user_exists(recipient):
            self._send_error(f"User '{recipient}' does not exist")
            return
        recipient_handler = self.state.get_connection(recipient)
        recipient_online = recipient_handler is not None
        msg = self.state.messages.store_private_message(
            sender=self.session.username, recipient=recipient, text=text,
            recipient_online=recipient_online, reply_to=packet["reply_to_message_id"],
        )
        payload = make_packet(
            PacketType.REPLY, message_id=msg["message_id"], sender=msg["sender"],
            to=recipient, text=msg["text"], reply_to_message_id=msg["reply_to"],
            state=msg["state"],
        )
        self.send({**payload, "echo": True})
        if recipient_online:
            recipient_handler.send(payload)

    # -- Admin ----------------------------------------------------------------

    def _handle_admin_request(self, packet: dict):
        """Return read-only admin dashboard data after re-checking the role."""
        action = packet.get("action")
        if action != "dashboard_snapshot":
            self.send(make_packet(PacketType.ADMIN_RESPONSE,
                                   action=action or "unknown", success=False,
                                   message="Unknown admin request"))
            return

        try:
            # Every manager call enforces ADMIN independently.
            stats = self.state.admin.get_stats(
                self.session.role,
                {
                    "connected_users": len(self.state.online_users()),
                    "active_rooms": len(self.state.rooms.list_rooms()),
                },
            )
            bans = self.state.admin.list_banned(self.session.role)
            logs = self.state.admin.get_moderation_logs(self.session.role, limit=200)

            self.send(make_packet(
                PacketType.ADMIN_RESPONSE,
                action="dashboard_snapshot",
                success=True,
                users=self.state.online_users(),
                rooms=self.state.rooms.list_rooms(),
                bans=bans,
                logs=logs,
                stats=stats,
            ))
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE,
                                   action="dashboard_snapshot", success=False,
                                   message=str(exc)))

    def _handle_kick(self, packet: dict):
        target = packet["username"]
        try:
            self.state.admin.kick_user(self.session.username, self.session.role, target,
                                        packet.get("reason", ""))
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="kick",
                                   success=False, message=str(exc)))
            return
        handler = self.state.get_connection(target)
        if handler:
            handler.send(make_packet(PacketType.KICK, reason=packet.get("reason", "")))
            handler._running = False
            try:
                handler.conn.close()
            except OSError:
                pass
        self.send(make_packet(PacketType.ADMIN_RESPONSE, action="kick", success=True,
                               username=target))
        self._handle_admin_request({"action": "dashboard_snapshot"})

    def _handle_ban(self, packet: dict):
        target = packet["username"]
        try:
            self.state.admin.ban_user(self.session.username, self.session.role, target,
                                       packet.get("reason", ""))
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="ban",
                                   success=False, message=str(exc)))
            return
        handler = self.state.get_connection(target)
        if handler:
            handler.send(make_packet(PacketType.BAN, reason=packet.get("reason", "")))
            handler._running = False
            try:
                handler.conn.close()
            except OSError:
                pass
        self.send(make_packet(PacketType.ADMIN_RESPONSE, action="ban", success=True,
                               username=target))
        self._handle_admin_request({"action": "dashboard_snapshot"})

    def _handle_unban(self, packet: dict):
        target = packet["username"]
        try:
            self.state.admin.unban_user(self.session.username, self.session.role, target)
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="unban", success=True,
                                   username=target))
            self._handle_admin_request({"action": "dashboard_snapshot"})
        except Exception as exc:
            self.send(make_packet(PacketType.ADMIN_RESPONSE, action="unban",
                                   success=False, message=str(exc)))

    def _handle_disconnect(self, packet: dict):
        self._running = False

    # -- Teardown -----------------------------------------------------------

    def _on_disconnect(self):
        username = self.session.username
        if username and self.state.get_connection(username) is self:
            self.state.unregister_connection(username)
            self.state.broadcast_user_status(username, "offline", exclude=None)
            self.state.broadcast_user_list()
            logger.info(f"{username} went offline")
        try:
            self.conn.close()
        except OSError:
            pass
        logger.info(f"Connection closed: {self.addr}")
