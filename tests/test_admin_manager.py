import pytest

from server.admin_manager import AdminError, AdminManager
from server.auth_manager import AuthManager
from shared.config import ROLE_ADMIN, ROLE_USER


def test_non_admin_cannot_ban(db):
    auth = AuthManager(db)
    admin = AdminManager(db)
    auth.register("bob", "password123")
    with pytest.raises(AdminError):
        admin.ban_user("bob", ROLE_USER, "someoneelse")


def test_admin_can_ban_and_it_is_persisted(db):
    auth = AuthManager(db)
    admin = AdminManager(db)
    auth.register("bob", "password123")

    admin.ban_user("admin", ROLE_ADMIN, "bob", "spamming")
    assert auth.is_banned("bob") is True


def test_admin_cannot_ban_self(db):
    admin = AdminManager(db)
    with pytest.raises(AdminError):
        admin.ban_user("admin", ROLE_ADMIN, "admin")


def test_admin_cannot_ban_another_admin(db):
    auth = AuthManager(db)  # creates default 'admin' account
    admin = AdminManager(db)
    # promote a second user to admin directly for this test
    auth.register("root2", "password123")
    db.execute("UPDATE users SET role = ? WHERE username = ?", (ROLE_ADMIN, "root2"))

    with pytest.raises(AdminError):
        admin.ban_user("admin", ROLE_ADMIN, "root2")


def test_unban_removes_ban(db):
    auth = AuthManager(db)
    admin = AdminManager(db)
    auth.register("bob", "password123")
    admin.ban_user("admin", ROLE_ADMIN, "bob", "test")
    assert auth.is_banned("bob") is True
    admin.unban_user("admin", ROLE_ADMIN, "bob")
    assert auth.is_banned("bob") is False


def test_moderation_log_recorded(db):
    auth = AuthManager(db)
    admin = AdminManager(db)
    auth.register("bob", "password123")
    admin.ban_user("admin", ROLE_ADMIN, "bob", "test reason")
    logs = admin.get_moderation_logs(ROLE_ADMIN)
    assert len(logs) == 1
    assert logs[0]["action"] == "BAN"
    assert logs[0]["target"] == "bob"


def test_non_admin_cannot_view_moderation_logs(db):
    admin = AdminManager(db)
    with pytest.raises(AdminError):
        admin.get_moderation_logs(ROLE_USER)
