"""
server/message_manager.py

Persists every message (public, private, room) to SQLite and manages
the private-message delivery state machine:

    SENT -> PENDING -> DELIVERED -> READ

Design notes on idempotency (important for the offline-sync feature):
Every state transition here is written as an UPDATE guarded by a WHERE
clause on the *current* state, e.g.

    UPDATE messages SET state='DELIVERED' WHERE message_id=? AND state='PENDING'

This makes acknowledgements safe to receive twice (a client that
retries an ack after a connection hiccup, or a server that re-sends a
sync batch after a crash) -- a duplicate ack simply matches zero rows
and is a no-op instead of corrupting the state or double-counting
anything. Messages are never deleted on delivery/read, matching the
"Connections That Stay" guarantee that history is preserved.
"""

from shared.protocol import DeliveryState, new_message_id, timestamp
from shared.security import ValidationError, validate_message_text
from shared.utils import get_logger

logger = get_logger("message_manager")


class MessageError(Exception):
    pass


class MessageManager:
    def __init__(self, db):
        self.db = db

    # -- Persistence ------------------------------------------------------

    def store_public_message(self, sender: str, text: str) -> dict:
        text = self._clean_text(text)
        message_id = new_message_id()
        ts = timestamp()
        self.db.execute(
            "INSERT INTO messages "
            "(message_id, scope, sender, recipient, text, created_at, state) "
            "VALUES (?, 'public', ?, NULL, ?, ?, 'DELIVERED')",
            (message_id, sender, text, ts),
        )
        return {"message_id": message_id, "sender": sender, "text": text, "ts": ts}

    def store_room_message(self, room_name: str, sender: str, text: str) -> dict:
        text = self._clean_text(text)
        message_id = new_message_id()
        ts = timestamp()
        self.db.execute(
            "INSERT INTO messages "
            "(message_id, scope, sender, recipient, text, created_at, state) "
            "VALUES (?, 'room', ?, ?, ?, ?, 'DELIVERED')",
            (message_id, sender, room_name, text, ts),
        )
        return {
            "message_id": message_id,
            "room_name": room_name,
            "sender": sender,
            "text": text,
            "ts": ts,
        }

    def store_private_message(
        self, sender: str, recipient: str, text: str, recipient_online: bool,
        reply_to: str = None,
    ) -> dict:
        text = self._clean_text(text)
        message_id = new_message_id()
        ts = timestamp()
        initial_state = DeliveryState.DELIVERED if recipient_online else DeliveryState.PENDING
        delivered_at = ts if recipient_online else None

        self.db.execute(
            "INSERT INTO messages "
            "(message_id, scope, sender, recipient, text, reply_to, created_at, "
            " state, delivered_at) "
            "VALUES (?, 'private', ?, ?, ?, ?, ?, ?, ?)",
            (message_id, sender, recipient, text, reply_to, ts, initial_state, delivered_at),
        )
        return {
            "message_id": message_id,
            "sender": sender,
            "recipient": recipient,
            "text": text,
            "reply_to": reply_to,
            "ts": ts,
            "state": initial_state,
        }

    @staticmethod
    def _clean_text(text: str) -> str:
        try:
            return validate_message_text(text)
        except ValidationError as exc:
            raise MessageError(str(exc))

    # -- Delivery state transitions ---------------------------------------

    def mark_delivered(self, message_id: str, recipient: str) -> bool:
        """
        Transition PENDING -> DELIVERED. Only the actual recipient may
        acknowledge their own message (enforced by the WHERE clause), and
        only from PENDING, so re-delivering an already-DELIVERED or
        already-READ message is a safe no-op (duplicate-ack protection).
        Returns True if a row was actually updated.
        """
        cur = self.db.execute(
            "UPDATE messages SET state = ?, delivered_at = ? "
            "WHERE message_id = ? AND recipient = ? AND state = ?",
            (DeliveryState.DELIVERED, timestamp(), message_id, recipient,
             DeliveryState.PENDING),
        )
        updated = cur.rowcount > 0
        if updated:
            logger.info(f"Message {message_id} DELIVERED to {recipient}")
        return updated

    def mark_read(self, message_id: str, recipient: str) -> bool:
        """
        Transition DELIVERED -> READ. Same idempotency guard as above.
        """
        cur = self.db.execute(
            "UPDATE messages SET state = ?, read_at = ? "
            "WHERE message_id = ? AND recipient = ? AND state = ?",
            (DeliveryState.READ, timestamp(), message_id, recipient,
             DeliveryState.DELIVERED),
        )
        updated = cur.rowcount > 0
        if updated:
            logger.info(f"Message {message_id} READ by {recipient}")
        return updated

    def get_pending_for(self, username: str, limit: int) -> list:
        rows = self.db.query_all(
            "SELECT message_id, sender, recipient, text, reply_to, created_at, state "
            "FROM messages WHERE recipient = ? AND state = ? "
            "ORDER BY created_at ASC LIMIT ?",
            (username, DeliveryState.PENDING, limit),
        )
        return [dict(row) for row in rows]

    def count_pending_for(self, username: str) -> int:
        row = self.db.query_one(
            "SELECT COUNT(*) AS c FROM messages WHERE recipient = ? AND state = ?",
            (username, DeliveryState.PENDING),
        )
        return row["c"] if row else 0

    def mark_all_pending_delivered(self, username: str):
        """
        Bulk-transition all of a user's PENDING messages to DELIVERED once
        they've been pushed to the client during offline_sync. The client
        still sends per-message MESSAGE_DELIVERED acks as a belt-and-braces
        confirmation, but this bulk update ensures a message is never
        stuck showing PENDING to the sender if the client crashes right
        after the sync batch arrives but before it can ack every message.
        """
        self.db.execute(
            "UPDATE messages SET state = ?, delivered_at = ? "
            "WHERE recipient = ? AND state = ?",
            (DeliveryState.DELIVERED, timestamp(), username, DeliveryState.PENDING),
        )

    def get_conversation(self, user_a: str, user_b: str, limit: int = 200) -> list:
        """Chat history between two users, oldest first, for UI history load."""
        rows = self.db.query_all(
            "SELECT message_id, sender, recipient, text, reply_to, created_at, "
            "state, delivered_at, read_at FROM messages "
            "WHERE scope = 'private' AND "
            "((sender = ? AND recipient = ?) OR (sender = ? AND recipient = ?)) "
            "ORDER BY created_at ASC LIMIT ?",
            (user_a, user_b, user_b, user_a, limit),
        )
        return [dict(row) for row in rows]

    def get_room_history(self, room_name: str, limit: int = 200) -> list:
        rows = self.db.query_all(
            "SELECT message_id, sender, recipient, text, created_at FROM messages "
            "WHERE scope = 'room' AND recipient = ? ORDER BY created_at ASC LIMIT ?",
            (room_name, limit),
        )
        return [dict(row) for row in rows]

    def get_public_history(self, limit: int = 200) -> list:
        rows = self.db.query_all(
            "SELECT message_id, sender, text, created_at FROM messages "
            "WHERE scope = 'public' ORDER BY created_at ASC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]
