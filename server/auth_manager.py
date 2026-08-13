"""
server/auth_manager.py

Registration, login, and banned-user enforcement. This is the ONLY
module that touches the `users` and `banned_users` tables.

Security principle enforced here: a client's claimed role or identity
is never trusted. The server looks up the user's role from the
database at login time and stores it server-side (on the ClientSession
object, see client_handler.py) -- the client never gets to say
"I am an admin" and have that believed.
"""

import time

from shared.config import ROLE_ADMIN, ROLE_USER
from shared.security import (
    ValidationError,
    hash_password,
    validate_password,
    validate_username,
    verify_password,
)
from shared.utils import get_logger

logger = get_logger("auth_manager")


class AuthError(Exception):
    """Raised for any registration/login failure with a user-facing reason."""


class AuthManager:
    def __init__(self, db):
        self.db = db
        self._ensure_default_admin()

    def _ensure_default_admin(self):
        """
        Create a default admin account on first run so there's always at
        least one admin able to log in and use moderation tools, without
        requiring manual SQL. Credentials are printed once to the server
        console; the admin should change the password in a real
        deployment (out of scope for this course project).
        """
        existing = self.db.query_one(
            "SELECT id FROM users WHERE role = ?", (ROLE_ADMIN,)
        )
        if existing:
            return
        username = "admin"
        password = "admin123"
        salt_hex, hash_hex = hash_password(password)
        try:
            self.db.execute(
                "INSERT INTO users (username, salt, password_hash, role, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (username, salt_hex, hash_hex, ROLE_ADMIN, time.time()),
            )
            logger.info(
                "Created default admin account -> username='admin' "
                "password='admin123' (please change in a real deployment)"
            )
        except Exception as exc:  # pragma: no cover - startup safeguard only
            logger.warning(f"Could not create default admin: {exc}")

    # -- Registration ---------------------------------------------------

    def register(self, username: str, password: str) -> dict:
        try:
            username = validate_username(username)
            password = validate_password(password)
        except ValidationError as exc:
            raise AuthError(str(exc))

        existing = self.db.query_one(
            "SELECT id FROM users WHERE username = ?", (username,)
        )
        if existing:
            raise AuthError("Username already exists")

        salt_hex, hash_hex = hash_password(password)
        self.db.execute(
            "INSERT INTO users (username, salt, password_hash, role, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (username, salt_hex, hash_hex, ROLE_USER, time.time()),
        )
        logger.info(f"Registered new user: {username}")
        return {"username": username, "role": ROLE_USER}

    # -- Login ------------------------------------------------------------

    def login(self, username: str, password: str) -> dict:
        if not isinstance(username, str) or not isinstance(password, str):
            raise AuthError("Invalid credentials")
        username = username.strip()

        banned = self.db.query_one(
            "SELECT reason FROM banned_users WHERE username = ?", (username,)
        )
        if banned:
            reason = banned["reason"] or "No reason provided"
            raise AuthError(f"This account is banned. Reason: {reason}")

        row = self.db.query_one(
            "SELECT username, salt, password_hash, role FROM users WHERE username = ?",
            (username,),
        )
        if row is None:
            raise AuthError("Invalid username or password")

        if not verify_password(password, row["salt"], row["password_hash"]):
            raise AuthError("Invalid username or password")

        self.db.execute(
            "UPDATE users SET last_login_at = ? WHERE username = ?",
            (time.time(), username),
        )
        logger.info(f"User logged in: {username} ({row['role']})")
        return {"username": row["username"], "role": row["role"]}

    # -- Moderation helpers (used by admin_manager, kept here since they
    #    touch the same tables) -------------------------------------------

    def is_banned(self, username: str) -> bool:
        row = self.db.query_one(
            "SELECT 1 FROM banned_users WHERE username = ?", (username,)
        )
        return row is not None

    def get_role(self, username: str) -> str:
        row = self.db.query_one(
            "SELECT role FROM users WHERE username = ?", (username,)
        )
        return row["role"] if row else ROLE_USER
