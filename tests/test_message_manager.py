from server.message_manager import MessageManager
from shared.protocol import DeliveryState


def test_public_message_stored(db):
    mm = MessageManager(db)
    msg = mm.store_public_message("alice", "hello everyone")
    assert msg["sender"] == "alice"
    history = mm.get_public_history()
    assert len(history) == 1
    assert history[0]["text"] == "hello everyone"


def test_private_message_online_recipient_is_delivered(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi bob", recipient_online=True)
    assert msg["state"] == DeliveryState.DELIVERED


def test_private_message_offline_recipient_is_pending(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi bob", recipient_online=False)
    assert msg["state"] == DeliveryState.PENDING
    pending = mm.get_pending_for("bob", limit=10)
    assert len(pending) == 1
    assert pending[0]["message_id"] == msg["message_id"]


def test_mark_delivered_transitions_pending_to_delivered(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi", recipient_online=False)
    updated = mm.mark_delivered(msg["message_id"], "bob")
    assert updated is True
    pending = mm.get_pending_for("bob", limit=10)
    assert pending == []


def test_duplicate_delivered_ack_is_idempotent(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi", recipient_online=False)
    first = mm.mark_delivered(msg["message_id"], "bob")
    second = mm.mark_delivered(msg["message_id"], "bob")  # duplicate ack
    assert first is True
    assert second is False  # no-op, already delivered


def test_mark_read_requires_delivered_first(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi", recipient_online=False)
    # trying to mark READ before DELIVERED should fail (still PENDING)
    read_result = mm.mark_read(msg["message_id"], "bob")
    assert read_result is False

    mm.mark_delivered(msg["message_id"], "bob")
    read_result = mm.mark_read(msg["message_id"], "bob")
    assert read_result is True


def test_wrong_recipient_cannot_ack_message(db):
    mm = MessageManager(db)
    msg = mm.store_private_message("alice", "bob", "hi", recipient_online=False)
    # someone who isn't the recipient tries to ack -- must not succeed
    updated = mm.mark_delivered(msg["message_id"], "mallory")
    assert updated is False


def test_conversation_history_between_two_users(db):
    mm = MessageManager(db)
    mm.store_private_message("alice", "bob", "hi bob", recipient_online=True)
    mm.store_private_message("bob", "alice", "hi alice", recipient_online=True)
    history = mm.get_conversation("alice", "bob")
    assert len(history) == 2
