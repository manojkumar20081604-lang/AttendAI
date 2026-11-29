"""
Unit Tests for Authentication Module
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import auth


class TestPasswordHashing:
    """Test password hashing and verification"""

    def test_secure_hash_roundtrip(self):
        """PBKDF2 hashes verify correctly and reject wrong passwords"""
        password_hash = auth._hash_password_secure("secret123")

        assert password_hash.startswith("pbkdf2_sha256$")
        assert auth.verify_password("secret123", password_hash)
        assert not auth.verify_password("wrong-password", password_hash)

    def test_hashes_are_salted(self):
        """Same password produces different hashes"""
        first = auth._hash_password_secure("secret123")
        second = auth._hash_password_secure("secret123")

        assert first != second
        assert auth.verify_password("secret123", first)
        assert auth.verify_password("secret123", second)

    def test_legacy_sha256_still_works(self):
        """Old unsalted SHA256 hashes remain verifiable"""
        legacy = auth._hash_password("admin123")

        assert auth.verify_password("admin123", legacy)
        assert not auth.verify_password("nope", legacy)

    def test_malformed_hash_rejected(self):
        """Malformed hashes never authenticate"""
        assert not auth.verify_password("x", "pbkdf2_sha256$bad")
        assert not auth.verify_password("x", "")


class TestDefaultUsers:
    """Test default account authentication"""

    def test_default_admin_login(self, test_db):
        user = auth.authenticate("admin", "admin123")

        assert user is not None
        assert user["role"] == "admin"

    def test_wrong_password_rejected(self, test_db):
        assert auth.authenticate("admin", "wrong") is None
        assert auth.authenticate("nobody", "admin123") is None
