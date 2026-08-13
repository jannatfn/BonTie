"""
shared/config.py

Centralized configuration for BonTie.
Keeping these values in one place means the server and every client
agree on the same network endpoint, buffer sizes, and database path.
"""

import os

# --- Network configuration -------------------------------------------------
HOST = "127.0.0.1"
PORT = 12345

# Maximum bytes read from the socket per recv() call.
# This is NOT the max message size -- it's just the chunk size used while
# filling the NDJSON receive buffer (see shared/packet.py).
RECV_CHUNK_SIZE = 4096

# Safety cap on a single line (one JSON message) to avoid a malicious or
# buggy client flooding server memory with an endless line with no '\n'.
MAX_MESSAGE_BYTES = 1 * 1024 * 1024  # 1 MB

# Socket-level heartbeat interval (seconds). Used by the client to send
# periodic "heartbeat" packets, and by the server to detect dead peers.
HEARTBEAT_INTERVAL_SECONDS = 20
HEARTBEAT_TIMEOUT_SECONDS = 60

# --- Database ----------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "bontie.db")

# --- Security ------------------------------------------------------------
PBKDF2_ITERATIONS = 200_000
SALT_BYTES = 16
HASH_NAME = "sha256"

# --- Roles -----------------------------------------------------------------
ROLE_USER = "USER"
ROLE_ADMIN = "ADMIN"

# --- Application limits -----------------------------------------------------
MAX_USERNAME_LEN = 32
MIN_USERNAME_LEN = 3
MIN_PASSWORD_LEN = 6
MAX_ROOM_NAME_LEN = 40
MAX_MESSAGE_TEXT_LEN = 4000

# Offline sync: cap how many pending private messages get pushed to a
# reconnecting client in a single batch (prevents overwhelming a client that
# has been offline for a long time).
OFFLINE_SYNC_BATCH_SIZE = 200

APP_NAME = "BonTie"
APP_TAGLINE = "Connections That Stay."
