from server.message_manager import MessageManager
from server.offline_message_manager import OfflineMessageManager
from shared.protocol import PacketType


def test_build_sync_packets_for_no_pending_messages(db):
    mm = MessageManager(db)
    sync = OfflineMessageManager(db, mm)
    packets = sync.build_sync_packets("bob")
    assert len(packets) == 1
    assert packets[0]["type"] == PacketType.OFFLINE_SYNC_COMPLETE
    assert packets[0]["count"] == 0


def test_build_sync_packets_delivers_pending_messages(db):
    mm = MessageManager(db)
    sync = OfflineMessageManager(db, mm)

    mm.store_private_message("alice", "bob", "msg1", recipient_online=False)
    mm.store_private_message("alice", "bob", "msg2", recipient_online=False)

    packets = sync.build_sync_packets("bob")
    # 2 private message packets + 1 completion packet
    assert len(packets) == 3
    assert packets[-1]["type"] == PacketType.OFFLINE_SYNC_COMPLETE
    assert packets[-1]["count"] == 2

    texts = [p["text"] for p in packets[:-1]]
    assert texts == ["msg1", "msg2"]  # ordered oldest-first


def test_sync_marks_messages_delivered_server_side(db):
    mm = MessageManager(db)
    sync = OfflineMessageManager(db, mm)
    mm.store_private_message("alice", "bob", "msg1", recipient_online=False)

    sync.build_sync_packets("bob")

    # after building sync packets, nothing should remain PENDING for bob
    assert mm.get_pending_for("bob", limit=10) == []


def test_sync_does_not_affect_other_users_pending_messages(db):
    mm = MessageManager(db)
    sync = OfflineMessageManager(db, mm)
    mm.store_private_message("alice", "bob", "for bob", recipient_online=False)
    mm.store_private_message("alice", "carol", "for carol", recipient_online=False)

    sync.build_sync_packets("bob")

    assert mm.get_pending_for("bob", limit=10) == []
    assert len(mm.get_pending_for("carol", limit=10)) == 1
