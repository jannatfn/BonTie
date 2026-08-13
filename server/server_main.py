"""
server/server_main.py

The TCP server entry point. Responsibilities:

    * Open one listening TCP/IPv4 socket (socket.AF_INET, socket.SOCK_STREAM).
    * Accept incoming connections in a loop; spawn one ClientHandler
      thread per connection ("one handler thread per client").
    * Own ServerState: the in-memory registry of who is currently
      connected (username -> ClientHandler), guarded by a lock, plus
      references to every DB-backed manager (auth, messages, rooms,
      admin, offline sync).

Clients never talk to each other directly -- all routing goes through
this process, which is what "centralized client-server architecture"
means in the spec.
"""

import socket
import threading

from server.admin_manager import AdminManager
from server.auth_manager import AuthManager
from server.client_handler import ClientHandler
from server.database import Database
from server.message_manager import MessageManager
from server.offline_message_manager import OfflineMessageManager
from server.room_manager import RoomManager
from shared.config import HOST, PORT
from shared.protocol import PacketType, make_packet
from shared.utils import get_logger

logger = get_logger("server_main")


class ServerState:
    """
    Shared, thread-safe state for the whole server process. Every
    ClientHandler thread holds a reference to the same ServerState
    instance, so 'who is online' and 'which room has which members' are
    consistent across all connections.
    """

    def __init__(self, db: Database):
        self.db = db
        self.auth = AuthManager(db)
        self.messages = MessageManager(db)
        self.rooms = RoomManager(db)
        self.admin = AdminManager(db)
        self.offline_sync = OfflineMessageManager(db, self.messages)

        self._connections = {}  # username -> ClientHandler
        self._lock = threading.RLock()
        self.start_time = None

    # -- Connection registry ------------------------------------------------

    def register_connection(self, username: str, handler: ClientHandler):
        with self._lock:
            self._connections[username] = handler

    def unregister_connection(self, username: str):
        with self._lock:
            self._connections.pop(username, None)

    def get_connection(self, username: str):
        with self._lock:
            return self._connections.get(username)

    def is_online(self, username: str) -> bool:
        with self._lock:
            return username in self._connections

    def online_users(self) -> list:
        with self._lock:
            return list(self._connections.keys())

    def user_exists(self, username: str) -> bool:
        row = self.db.query_one("SELECT 1 FROM users WHERE username = ?", (username,))
        return row is not None

    # -- Broadcast helpers ----------------------------------------------------

    def broadcast(self, packet: dict, exclude: str = None):
        with self._lock:
            targets = list(self._connections.items())
        for username, handler in targets:
            if username == exclude:
                continue
            handler.send(packet)

    def broadcast_user_status(self, username: str, status: str, exclude: str = None):
        self.broadcast(make_packet(PacketType.USER_STATUS, username=username,
                                    status=status), exclude=exclude)

    def broadcast_user_list(self):
        self.broadcast(make_packet(PacketType.USER_LIST, users=self.online_users()))

    def send_room_list(self, handler):
        if not handler.session.username:
            return
        handler.send(make_packet(
            PacketType.ROOM_LIST,
            rooms=self.rooms.list_rooms(handler.session.username),
        ))

    def broadcast_room_list(self):
        with self._lock:
            targets = list(self._connections.values())
        for handler in targets:
            self.send_room_list(handler)


class BonTieServer:
    def __init__(self, host: str = HOST, port: int = PORT):
        self.host = host
        self.port = port
        self.db = Database()
        self.state = ServerState(self.db)
        self._server_socket = None
        self._running = False

    def start(self):
        # AF_INET = IPv4, SOCK_STREAM = TCP.
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # SO_REUSEADDR lets us restart the server quickly during
        # development without hitting "Address already in use" while the
        # OS still has the old socket in TIME_WAIT.
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_socket.bind((self.host, self.port))
        self._server_socket.listen()
        self._running = True

        import time
        self.state.start_time = time.time()

        logger.info(f"BonTie server listening on {self.host}:{self.port} (TCP/IPv4)")
        logger.info("Waiting for client connections...")

        try:
            while self._running:
                try:
                    conn, addr = self._server_socket.accept()
                except OSError:
                    break
                handler = ClientHandler(conn, addr, self.state)
                handler.start()
        except KeyboardInterrupt:
            logger.info("Shutting down (KeyboardInterrupt)...")
        finally:
            self.stop()

    def stop(self):
        self._running = False
        if self._server_socket:
            try:
                self._server_socket.close()
            except OSError:
                pass
        self.db.close()
        logger.info("Server stopped.")


def main():
    server = BonTieServer()
    server.start()


if __name__ == "__main__":
    main()
