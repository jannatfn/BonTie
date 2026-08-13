"""
tests/conftest.py

Provides a fresh, isolated SQLite database (a temp file, not
data/bontie.db) for every test that needs one, so tests never interfere
with each other or with a real running server's database.
"""

import pytest

from server.database import Database


@pytest.fixture
def db(tmp_path):
    db_path = str(tmp_path / "test_bontie.db")
    database = Database(db_path=db_path)
    yield database
    database.close()
