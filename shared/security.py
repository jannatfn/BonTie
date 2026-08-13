"""
shared/security.py

Password hashing and basic input validation shared by client (for
early UX feedback) and server (for authoritative enforcement).

IMPORTANT: The client-side validation here is a convenience only. The
server NEVER trusts it and re-validates everything itself, because a
malicious client could bypass the GUI entirely and speak the protocol
by hand over a raw socket.
"""

import hashlib
import hmac
import os
import re

from shared.config import (
    HASH_NAME,
    MAX_MESSAGE_TEXT_LEN,
    MAX_ROOM_NAME_LEN,
    MAX_USERNAME_LEN,
    MIN_PASSWORD_LEN,
    MIN_USERNAME_LEN,
    PBKDF2_ITERATIONS,
    SALT_BYTES,
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
ROOM_NAME_RE = re.compile(r"^[A-Za-z0-9 _\-]+$")


def hash_password(password: str, salt: bytes = None) -> tuple:
    """
    Hash a password with PBKDF2-HMAC.

    A random salt is generated per-user so that two users with the same
    password get different hashes (defeats rainbow tables), and the
    hashing is deliberately slow (200k iterations) to make brute force
    attacks on a stolen database expensive.

    Returns (salt_hex, hash_hex).
    """
    if salt is None:
        salt = os.urandom(SALT_BYTES)
    derived = hashlib.pbkdf2_hmac(
        HASH_NAME, password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return salt.hex(), derived.hex()


def verify_password(password: str, salt_hex: str, expected_hash_hex: str) -> bool:
    """
    Recompute the hash with the stored salt and compare using a
    constant-time comparison (hmac.compare_digest) to avoid leaking
    timing information about how many hash bytes matched.
    """
    salt = bytes.fromhex(salt_hex)
    _, computed_hash_hex = hash_password(password, salt)
    return hmac.compare_digest(computed_hash_hex, expected_hash_hex)


class ValidationError(Exception):
    pass


def validate_username(username: str) -> str:
    if not isinstance(username, str):
        raise ValidationError("Username must be a string")
    username = username.strip()
    if not (MIN_USERNAME_LEN <= len(username) <= MAX_USERNAME_LEN):
        raise ValidationError(
            f"Username must be {MIN_USERNAME_LEN}-{MAX_USERNAME_LEN} characters"
        )
    if not USERNAME_RE.match(username):
        raise ValidationError(
            "Username may only contain letters, numbers, and underscores"
        )
    return username


def validate_password(password: str) -> str:
    if not isinstance(password, str):
        raise ValidationError("Password must be a string")
    if len(password) < MIN_PASSWORD_LEN:
        raise ValidationError(
            f"Password must be at least {MIN_PASSWORD_LEN} characters"
        )
    return password


def validate_message_text(text: str) -> str:
    if not isinstance(text, str):
        raise ValidationError("Message text must be a string")
    text = text.strip()
    if not text:
        raise ValidationError("Message text cannot be empty")
    if len(text) > MAX_MESSAGE_TEXT_LEN:
        raise ValidationError(
            f"Message text exceeds {MAX_MESSAGE_TEXT_LEN} characters"
        )
    return text


def validate_room_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValidationError("Room name must be a string")
    name = name.strip()
    if not (1 <= len(name) <= MAX_ROOM_NAME_LEN):
        raise ValidationError(
            f"Room name must be 1-{MAX_ROOM_NAME_LEN} characters"
        )
    if not ROOM_NAME_RE.match(name):
        raise ValidationError(
            "Room name may only contain letters, numbers, spaces, "
            "hyphens, and underscores"
        )
    return name
