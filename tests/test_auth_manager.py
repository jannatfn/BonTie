import pytest

from server.auth_manager import AuthError, AuthManager
from shared.config import ROLE_USER


def test_register_and_login(db):
    auth = AuthManager(db)
    info = auth.register("charlie", "password123")
    assert info["username"] == "charlie"
    assert info["role"] == ROLE_USER

    logged_in = auth.login("charlie", "password123")
    assert logged_in["username"] == "charlie"


def test_register_duplicate_username_rejected(db):
    auth = AuthManager(db)
    auth.register("dana", "password123")
    with pytest.raises(AuthError):
        auth.register("dana", "anotherpassword")


def test_login_wrong_password_rejected(db):
    auth = AuthManager(db)
    auth.register("erin", "password123")
    with pytest.raises(AuthError):
        auth.login("erin", "wrongpassword")


def test_login_nonexistent_user_rejected(db):
    auth = AuthManager(db)
    with pytest.raises(AuthError):
        auth.login("ghost", "whatever123")


def test_default_admin_created_on_first_run(db):
    auth = AuthManager(db)
    assert auth.get_role("admin") == "ADMIN"


def test_banned_user_cannot_login(db):
    auth = AuthManager(db)
    auth.register("frank", "password123")
    db.execute(
        "INSERT INTO banned_users (username, banned_by, reason, banned_at) "
        "VALUES (?, ?, ?, 0)",
        ("frank", "admin", "testing"),
    )
    with pytest.raises(AuthError):
        auth.login("frank", "password123")


def test_register_rejects_short_password(db):
    auth = AuthManager(db)
    with pytest.raises(AuthError):
        auth.register("gina", "123")
