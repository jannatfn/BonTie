"""
client/controllers/chat_controller.py

Sits between the PySide6 UI and NetworkClient. The UI calls plain
Python methods on this controller (send_private_message, login, ...);
the controller builds protocol packets and sends them. Incoming
packets from the server arrive via NetworkClient.packet_received and
are dispatched here to update in-memory state and emit Qt signals the
UI windows connect to for redrawing.

Keeping this translation layer separate from both network_client.py
(pure sockets) and the ui/ package (pure widgets) is what "strictly
separate networking, business logic, and UI" means in practice.
"""

from PySide6.QtCore import QObject, Signal

from client.network_client import NetworkClient
from shared.protocol import PacketType, make_packet
from shared.utils import get_logger

logger = get_logger("chat_controller")


class ChatController(QObject):
    # UI-facing signals
    login_result = Signal(bool, str, str)          # success, username, message
    register_result = Signal(bool, str)             # success, message
    public_message_received = Signal(dict)
    private_message_received = Signal(dict)
    room_message_received = Signal(dict)
    user_list_updated = Signal(list)
    user_status_changed = Signal(str, str)          # username, status
    room_list_updated = Signal(list)
    room_action_result = Signal(dict)
    room_join_request_received = Signal(dict)
    typing_received = Signal(str)
    reaction_received = Signal(dict)
    delivery_update = Signal(str, str)              # message_id, new_state
    offline_sync_complete = Signal(int)
    admin_response = Signal(dict)
    kicked = Signal(str)
    banned = Signal(str)
    error_received = Signal(str)
    disconnected = Signal(str)

    def __init__(self):
        super().__init__()
        self.network = NetworkClient()
        self.network.packet_received.connect(self._on_packet)
        self.network.connection_lost.connect(self.disconnected)
        self.network.connection_error.connect(self.disconnected)
        self.username = None
        self.role = None

    # -- Connection / auth ----------------------------------------------------

    def connect_to_server(self, host: str, port: int):
        self.network.connect_to_server(host, port)

    def register(self, username: str, password: str):
        self.network.send(make_packet(PacketType.REGISTER, username=username,
                                       password=password))

    def login(self, username: str, password: str):
        self.network.send(make_packet(PacketType.LOGIN, username=username,
                                       password=password))

    def logout(self):
        try:
            self.network.send(make_packet(PacketType.LOGOUT))
        finally:
            self.network.close()

    # -- Messaging --------------------------------------------------------

    def send_public_message(self, text: str):
        self.network.send(make_packet(PacketType.MESSAGE, text=text))

    def send_private_message(self, to: str, text: str):
        self.network.send(make_packet(PacketType.PRIVATE_MESSAGE, to=to, text=text))

    def send_reply(self, to: str, text: str, reply_to_message_id: str):
        self.network.send(make_packet(PacketType.REPLY, to=to, text=text,
                                       reply_to_message_id=reply_to_message_id))

    def ack_delivered(self, message_id: str):
        self.network.send(make_packet(PacketType.MESSAGE_DELIVERED, message_id=message_id))

    def ack_read(self, message_id: str):
        self.network.send(make_packet(PacketType.MESSAGE_READ, message_id=message_id))

    def send_typing(self, target: str):
        self.network.send(make_packet(PacketType.TYPING, target=target))

    def send_reaction(self, message_id: str, emoji: str):
        self.network.send(make_packet(PacketType.REACTION, message_id=message_id, emoji=emoji))

    # -- Rooms --------------------------------------------------------------

    def create_room(self, room_name: str):
        self.network.send(make_packet(PacketType.ROOM_CREATE, room_name=room_name))

    def join_room(self, room_name: str):
        self.network.send(make_packet(PacketType.ROOM_JOIN, room_name=room_name))

    def approve_room_request(self, room_name: str, username: str):
        self.network.send(make_packet(PacketType.ROOM_JOIN_APPROVE, room_name=room_name, username=username))

    def reject_room_request(self, room_name: str, username: str):
        self.network.send(make_packet(PacketType.ROOM_JOIN_REJECT, room_name=room_name, username=username))

    def leave_room(self, room_name: str):
        self.network.send(make_packet(PacketType.ROOM_LEAVE, room_name=room_name))

    def send_room_message(self, room_name: str, text: str):
        self.network.send(make_packet(PacketType.ROOM_MESSAGE, room_name=room_name, text=text))

    # -- Admin --------------------------------------------------------------

    def kick_user(self, username: str, reason: str = ""):
        self.network.send(make_packet(PacketType.KICK, username=username, reason=reason))

    def ban_user(self, username: str, reason: str = ""):
        self.network.send(make_packet(PacketType.BAN, username=username, reason=reason))

    def unban_user(self, username: str):
        self.network.send(make_packet(PacketType.UNBAN, username=username))

    def request_admin_dashboard(self):
        """Ask the server for the complete, current admin dashboard snapshot."""
        self.network.send(make_packet(PacketType.ADMIN_REQUEST, action="dashboard_snapshot"))

    # -- Incoming packet dispatch --------------------------------------------

    def _on_packet(self, packet: dict):
        packet_type = packet.get("type")
        handler = getattr(self, f"_on_{packet_type}", None)
        if handler:
            handler(packet)
        else:
            logger.warning(f"No handler for incoming packet type: {packet_type}")

    def _on_register_response(self, packet: dict):
        self.register_result.emit(packet.get("success", False), packet.get("message", ""))

    def _on_login_response(self, packet: dict):
        success = packet.get("success", False)
        if success:
            self.username = packet.get("username")
            self.role = packet.get("role")
        self.login_result.emit(success, packet.get("username", ""), packet.get("message", ""))

    def _on_message(self, packet: dict):
        self.public_message_received.emit(packet)

    def _on_private_message(self, packet: dict):
        self.private_message_received.emit(packet)
        # Auto-ack delivery the moment the UI layer has the packet, unless
        # it's our own echoed outgoing message.
        if not packet.get("echo") and packet.get("message_id"):
            self.ack_delivered(packet["message_id"])

    def _on_reply(self, packet: dict):
        self.private_message_received.emit(packet)
        if not packet.get("echo") and packet.get("message_id"):
            self.ack_delivered(packet["message_id"])

    def _on_room_message(self, packet: dict):
        self.room_message_received.emit(packet)

    def _on_offline_sync_complete(self, packet: dict):
        self.offline_sync_complete.emit(packet.get("count", 0))

    def _on_user_list(self, packet: dict):
        self.user_list_updated.emit(packet.get("users", []))

    def _on_user_status(self, packet: dict):
        self.user_status_changed.emit(packet.get("username", ""), packet.get("status", ""))

    def _on_room_list(self, packet: dict):
        self.room_list_updated.emit(packet.get("rooms", []))

    def _on_admin_response(self, packet: dict):
        self.room_action_result.emit(packet)
        self.admin_response.emit(packet)

    def _on_room_join_request(self, packet: dict):
        self.room_join_request_received.emit(packet)

    def _on_typing(self, packet: dict):
        self.typing_received.emit(packet.get("sender", ""))

    def _on_reaction(self, packet: dict):
        self.reaction_received.emit(packet)

    def _on_message_delivered(self, packet: dict):
        self.delivery_update.emit(packet.get("message_id", ""), "DELIVERED")

    def _on_message_read(self, packet: dict):
        self.delivery_update.emit(packet.get("message_id", ""), "READ")

    def _on_kick(self, packet: dict):
        self.kicked.emit(packet.get("reason", ""))
        self.network.close()

    def _on_ban(self, packet: dict):
        self.banned.emit(packet.get("reason", ""))
        self.network.close()

    def _on_error(self, packet: dict):
        self.error_received.emit(packet.get("message", "Unknown error"))

    def _on_heartbeat(self, packet: dict):
        pass  # keepalive, nothing to do
