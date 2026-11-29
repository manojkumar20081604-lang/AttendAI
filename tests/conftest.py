"""Shared pytest fixtures."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import config
import database


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database with the real schema."""
    test_db_path = tmp_path / "test_attendance.db"

    original_db_path = config.DB_PATH
    config.DB_PATH = test_db_path

    database.close_connection()
    database.init_database()

    yield test_db_path

    database.close_connection()
    config.DB_PATH = original_db_path
