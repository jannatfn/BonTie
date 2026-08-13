import pytest

from shared.security import (
    ValidationError,
    hash_password,
    validate_message_text,
    validate_password,
    validate_room_name,
    validate_username,
    verify_password,
)


def test_hash_password_generates_unique_salts():
    salt1, hash1 = hash_password("mypassword123")
    salt2, hash2 = hash_password("mypassword123")
    assert salt1 != salt2
    assert hash1 != hash2  # different salt -> different hash, same password


def test_verify_password_correct():
    salt, hashed = hash_password("correcthorse")
    assert verify_password("correcthorse", salt, hashed) is True


def test_verify_password_incorrect():
    salt, hashed = hash_password("correcthorse")
    assert verify_password("wrongpassword", salt, hashed) is False


def test_validate_username_ok():
    assert validate_username("alice_01") == "alice_01"


def test_validate_username_too_short():
    with pytest.raises(ValidationError):
        validate_username("ab")


def test_validate_username_bad_chars():
    with pytest.raises(ValidationError):
        validate_username("alice!!")


def test_validate_password_too_short():
    with pytest.raises(ValidationError):
        validate_password("123")


def test_validate_message_text_empty():
    with pytest.raises(ValidationError):
        validate_message_text("   ")


def test_validate_room_name_ok():
    assert validate_room_name("General Chat") == "General Chat"


def test_validate_room_name_bad_chars():
    with pytest.raises(ValidationError):
        validate_room_name("room$$$")
