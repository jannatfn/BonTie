# BonTie — *Connections That Stay.*

A multi-client TCP chat application built with Python and PySide6 for a
Computer Networking course project. BonTie demonstrates a real
client-server socket architecture, an application-layer JSON protocol
with proper TCP message framing, authentication, SQLite persistence,
and — its signature feature — **offline message delivery with
synchronization and delivery/read receipts**.

> Independently designed. The Talkify repository was used only as a
> conceptual reference during planning; no code, UI, architecture, or
> assets were copied from it.

---

## 1. Architecture

```
Client A ─┐
Client B ─┼──►  TCP Server (127.0.0.1:12345)  ──►  SQLite (data/bontie.db)
Client C ─┘
```

Clients never talk to each other directly. Every message, room action,
and admin command is routed through the server, which is the single
source of truth for identity, roles, membership, and delivery state.

```
BonTie/
├── client/
│   ├── network_client.py       # raw socket + background recv thread (Qt signals)
│   ├── controllers/
│   │   └── chat_controller.py  # UI <-> protocol translation layer
│   └── ui/                     # PySide6 windows, widgets, QSS theme
├── server/
│   ├── server_main.py          # listens, accepts, owns ServerState
│   ├── client_handler.py       # one thread per connected client
│   ├── auth_manager.py         # register/login/ban enforcement
│   ├── message_manager.py      # message persistence + delivery states
│   ├── offline_message_manager.py  # offline sync (signature feature)
│   ├── room_manager.py         # chat rooms
│   ├── admin_manager.py        # kick/ban/unban/moderation logs
│   └── database.py             # SQLite schema + thread-safe connection
├── shared/
│   ├── config.py                # host/port/limits shared by both sides
│   ├── protocol.py              # packet types, DeliveryState, validation
│   ├── packet.py                # NDJSON framing (RecvBuffer, send_packet)
│   ├── security.py              # PBKDF2 hashing + input validation
│   └── utils.py                 # logging, timestamp formatting
├── tests/                       # pytest suite (see §4)
├── data/bontie.db                # created automatically on first run
├── main_server.py
├── main_client.py
└── requirements.txt
```

---

## 2. How to run

```bash
pip install -r requirements.txt

# Terminal 1 — start the server
python main_server.py

# Terminal 2, 3, ... — one per user
python main_client.py
```

The server listens on `127.0.0.1:12345` by default (`shared/config.py`).
A default admin account is created automatically on first run:

```
username: admin
password: admin123
```

Change this in a real deployment — it exists only so the admin
dashboard is reachable without hand-editing SQL.

Register a couple of normal users from different client windows, then
try public chat, private messages, and rooms between them.

---

## 3. Key networking concepts demonstrated

**TCP is a byte stream, not a message stream.** A single `send()` on
one end is not guaranteed to arrive as one `recv()` on the other —
the OS is free to split or coalesce data. BonTie solves this with
**NDJSON framing** (`shared/packet.py`): every packet is one JSON
object terminated by `\n`, and `RecvBuffer` buffers raw bytes until a
full line is available, regardless of how the stream was chunked.

**TCP guarantees reliable, ordered delivery only between two currently
connected endpoints.** It has no concept of "deliver this later when
the other side comes back." Offline delivery is therefore an
**application-level feature** built on top of TCP using SQLite +
unique message IDs + explicit acknowledgements + a sync handshake at
login (see `server/offline_message_manager.py`).

**One thread per client + a shared lock.** `client_handler.py` runs
one `ClientHandler` thread per socket; all threads share one
`ServerState` (registry of who's online) and one SQLite connection,
both guarded by locks, since multiple threads mutate them concurrently.

**Server-side authority.** No packet field is ever trusted for
identity, role, or permissions. `ClientSession` (set only at
successful login) is the sole source of "who is this connection," and
every admin action re-checks the role from that session, not from
the incoming packet.

**Idempotent state transitions.** Delivery-state updates are written
as `UPDATE ... WHERE state = '<expected current state>'`, so a
duplicate acknowledgement (e.g. after a dropped connection and retry)
simply matches zero rows instead of corrupting state.

---

## 4. Testing

```bash
pip install pytest
pytest tests/ -v
```

Covers: NDJSON framing (partial/multi/split-boundary messages), packet
schema validation, PBKDF2 hashing, registration/login/duplicate/banned
users, public/private/room messaging, delivery-state transitions and
their idempotency, offline sync batching, room membership, and admin
authorization (including "non-admin cannot ban", "admin cannot ban
another admin", "admin cannot ban self").

**Manual multi-client walkthrough** (the critical end-to-end test from
the spec):

1. `python main_server.py`
2. Start Client A, log in as `alice`; start Client B, log in as `bob`.
3. From A, send Bob a private message → shows ✓✓ (Delivered) once Bob's
   client is open on that conversation, then ✓✓ in accent color (Read)
   once he opens it.
4. Close Client B.
5. From A, send Bob another message → stored `PENDING` (Bob is offline;
   A's own copy still shows a single ✓).
6. Restart Client B and log in as `bob` again.
7. Server pushes the pending message; B's UI shows the
   "Welcome back! You have 1 message waiting for you." banner.
8. B's client auto-acknowledges delivery; opening the conversation with
   Alice sends the read receipt, and Alice's tick updates to Read.
9. Restart the server entirely, log both clients back in, and confirm
   the earlier messages are still present (via chat history) and were
   not delivered a second time.

---

## 5. Known issues / limitations (course-project scope)

- The default admin's password is a fixed placeholder printed to the
  server console on first run; there's no "change password" flow yet.
- Only one admin account is protected from being banned by another
  admin; there's no admin hierarchy beyond `USER`/`ADMIN`.
- Room messages intentionally do **not** go through the offline-sync
  pending queue (by design, per the spec, to avoid unbounded pending
  rows for large rooms) — a member who was offline when a room message
  was sent will only see it by scrolling room history after joining,
  not via a push notification.
- Reconnect/heartbeat timeout handling detects a dead TCP peer via
  `recv()` returning empty/erroring, but there's no explicit
  server-side timer that proactively drops a client that stops
  responding to heartbeats without closing its socket (e.g. a frozen
  process holding an established connection open). This is a
  reasonable next step if extending the project.
- The UI's reply/reaction features are functional end-to-end on the
  wire but kept intentionally simple visually (no full inline
  reaction picker).
- No TLS: this is a plaintext TCP protocol, appropriate for a local
  networking-course demo, not production deployment.
