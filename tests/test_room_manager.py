import pytest

from server.room_manager import RoomError, RoomManager


def test_create_room(db):
    rm = RoomManager(db)
    name = rm.create_room("General", "alice")
    assert name == "General"
    assert rm.is_member("General", "alice")  # creator auto-joins


def test_create_duplicate_room_rejected(db):
    rm = RoomManager(db)
    rm.create_room("General", "alice")
    with pytest.raises(RoomError):
        rm.create_room("General", "bob")


def test_join_nonexistent_room_rejected(db):
    rm = RoomManager(db)
    with pytest.raises(RoomError):
        rm.join_room("Ghost Room", "bob")


def test_join_and_leave_room(db):
    rm = RoomManager(db)
    rm.create_room("General", "alice")
    rm.join_room("General", "bob")
    assert rm.is_member("General", "bob")
    rm.leave_room("General", "bob")
    assert not rm.is_member("General", "bob")


def test_get_members(db):
    rm = RoomManager(db)
    rm.create_room("General", "alice")
    rm.join_room("General", "bob")
    members = set(rm.get_members("General"))
    assert members == {"alice", "bob"}


def test_rejoin_is_idempotent(db):
    rm = RoomManager(db)
    rm.create_room("General", "alice")
    rm.join_room("General", "alice")  # already a member, must not error
    assert rm.get_members("General") == ["alice"]


def test_non_creator_join_requires_approval(db):
    rm = RoomManager(db)
    rm.create_room("Private", "alice")
    assert rm.request_join("Private", "bob") == "requested"
    assert not rm.is_member("Private", "bob")
    assert rm.is_pending("Private", "bob")


def test_creator_can_approve_join_request(db):
    rm = RoomManager(db)
    rm.create_room("Private", "alice")
    rm.request_join("Private", "bob")
    rm.approve_request("Private", "bob", "alice")
    assert rm.is_member("Private", "bob")
    assert not rm.is_pending("Private", "bob")


def test_non_creator_cannot_approve_request(db):
    rm = RoomManager(db)
    rm.create_room("Private", "alice")
    rm.request_join("Private", "bob")
    with pytest.raises(RoomError):
        rm.approve_request("Private", "bob", "bob")


def test_creator_can_reject_join_request(db):
    rm = RoomManager(db)
    rm.create_room("Private", "alice")
    rm.request_join("Private", "bob")
    rm.reject_request("Private", "bob", "alice")
    assert not rm.is_member("Private", "bob")
    assert not rm.is_pending("Private", "bob")
