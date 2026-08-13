"""
server/offline_message_manager.py

Implements BonTie's signature feature: offline message delivery.

TCP only guarantees reliable, ordered delivery *between two currently
connected endpoints*. It has no idea what "offline" or "later" means --
if the recipient socket doesn't exist, there is nothing TCP can do.
Offline delivery is therefore an application-level feature, built on
top of TCP, using:

    * SQLite persistence   (message survives server/client restarts)
    * Unique message IDs   (server and client can refer to the exact
                             same message unambiguously)
    * Explicit acknowledgements (MESSAGE_DELIVERED / MESSAGE_READ)
    * A synchronization handshake run at login time

Flow when a user logs back in:

    1. Client authenticates (auth_manager).
    2. client_handler registers the new active connection.
    3. OfflineMessageManager.sync(username) is called:
         a. fetch every PENDING message addressed to this user
         b. send them to the client as a batch of PRIVATE_MESSAGE
            packets, followed by one OFFLINE_SYNC_COMPLETE packet
         c. bulk-mark them DELIVERED server-side immediately (see
            MessageManager.mark_all_pending_delivered) so a message
            can never appear stuck as PENDING to the sender even if the
            client crashes mid-sync
    4. The client's UI, upon receiving each message, still sends its own
       MESSAGE_DELIVERED ack (redundant with step 3c, which is fine --
       both are idempotent) and later a MESSAGE_READ ack when the user
       actually opens the conversation.

Resilience:
    * Reconnect mid-sync: if the client disconnects before finishing a
      sync, nothing is lost -- messages are already DELIVERED in the DB
      (durable), and un-acked-as-READ messages simply remain visible as
      unread the next time the client loads history.
    * Duplicate acks: guarded by MessageManager's state-conditioned
      UPDATE statements (WHERE state = 'PENDING' / 'DELIVERED').
    * Server retries: re-sending the same PRIVATE_MESSAGE packet twice
      is harmless because the client keys its UI/local store by
      message_id.
"""

from shared.config import OFFLINE_SYNC_BATCH_SIZE
from shared.protocol import PacketType, make_packet
from shared.utils import get_logger

logger = get_logger("offline_sync")


class OfflineMessageManager:
    def __init__(self, db, message_manager):
        self.db = db
        self.message_manager = message_manager

    def build_sync_packets(self, username: str) -> list:
        """
        Build the list of packets to send to a user who just logged in:
        one PRIVATE_MESSAGE per pending message, then one
        OFFLINE_SYNC_COMPLETE summary packet. Does not touch the socket
        directly -- client_handler.py sends these through the normal
        send_packet() path, keeping this module free of I/O concerns.
        """
        pending = self.message_manager.get_pending_for(
            username, OFFLINE_SYNC_BATCH_SIZE
        )
        packets = []
        for msg in pending:
            packets.append(
                make_packet(
                    PacketType.PRIVATE_MESSAGE,
                    message_id=msg["message_id"],
                    sender=msg["sender"],
                    to=msg["recipient"],
                    text=msg["text"],
                    reply_to=msg["reply_to"],
                    created_at=msg["created_at"],
                    state="DELIVERED",
                    offline_sync=True,
                )
            )

        if pending:
            # Mark them delivered server-side right away -- see module
            # docstring for why this is done even before client acks.
            self.message_manager.mark_all_pending_delivered(username)
            logger.info(
                f"Synchronizing {len(pending)} offline message(s) to {username}"
            )

        packets.append(
            make_packet(
                PacketType.OFFLINE_SYNC_COMPLETE,
                count=len(pending),
            )
        )
        return packets
