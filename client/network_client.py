"""
client/network_client.py

Client-side TCP networking. Owns the socket connection to the BonTie
server, runs a background thread that continuously reads bytes and
feeds them through the shared RecvBuffer (same NDJSON framing logic
used by the server), and re-emits every decoded packet as a Qt signal
so the UI/controller layer never touches sockets directly.

Using Qt signals to cross from the network thread into the UI thread
is important: PySide6 widgets are not thread-safe and must only be
touched from the main/UI thread. Signals queue the call onto the Qt
event loop automatically (queued connection across threads), so
controllers can safely update widgets from a slot connected to
`packet_received` without manual locking.
"""

import socket
import threading

from PySide6.QtCore import QObject, Signal

from shared.config import HEARTBEAT_INTERVAL_SECONDS, HOST, PORT
from shared.packet import RecvBuffer, send_packet
from shared.protocol import PacketType, ProtocolError, make_packet
from shared.utils import get_logger

logger = get_logger("network_client")


class NetworkClient(QObject):
    packet_received = Signal(dict)
    connection_lost = Signal(str)
    connection_error = Signal(str)

    def __init__(self):
        super().__init__()
        self.sock = None
        self._recv_buffer = RecvBuffer()
        self._recv_thread = None
        self._heartbeat_thread = None
        self._running = False
        self._send_lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        return self.sock is not None and self._running

    def connect_to_server(self, host: str = HOST, port: int = PORT, timeout: float = 5.0):
        """
        Open a TCP/IPv4 connection to the server. Raises OSError/socket
        errors on failure (caller/UI is expected to catch and show a
        friendly message).
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((host, port))
        sock.settimeout(None)  # switch to blocking mode for the recv loop
        self.sock = sock
        self._running = True

        self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        self._recv_thread.start()

        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._heartbeat_thread.start()

        logger.info(f"Connected to server {host}:{port}")

    def send(self, packet: dict):
        if not self.is_connected:
            raise ConnectionError("Not connected to server")
        with self._send_lock:
            send_packet(self.sock, packet)

    def close(self):
        self._running = False
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    # -- Background threads --------------------------------------------------

    def _recv_loop(self):
        while self._running:
            try:
                raw = self.sock.recv(4096)
            except OSError:
                break
            if not raw:
                break
            try:
                packets = self._recv_buffer.feed(raw)
            except ProtocolError as exc:
                self.connection_error.emit(str(exc))
                break
            for packet in packets:
                self.packet_received.emit(packet)

        was_running = self._running
        self._running = False
        if was_running:
            self.connection_lost.emit("Connection to server was lost")

    def _heartbeat_loop(self):
        import time
        while self._running:
            time.sleep(HEARTBEAT_INTERVAL_SECONDS)
            if not self._running:
                break
            try:
                self.send(make_packet(PacketType.HEARTBEAT))
            except (OSError, ConnectionError):
                break
