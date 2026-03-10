"""Unit tests for auth service."""

import pytest

from app.services.auth import hash_password, verify_password, create_access_token, decode_token
from app.utils.exceptions import AuthenticationError


class TestPasswordHashing:
    def test_hash_not_plaintext(self):
        hashed = hash_password("mypassword")
        assert hashed != "mypassword"
        assert hashed.startswith("$2b$")

    def test_verify_correct_password(self):
        hashed = hash_password("secret123")
        assert verify_password("secret123", hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("secret123")
        assert verify_password("wrongpassword", hashed) is False

    def test_hash_is_unique(self):
        """Two hashes of the same password should differ (random salt)."""
        h1 = hash_password("samepassword")
        h2 = hash_password("samepassword")
        assert h1 != h2

    def test_empty_password(self):
        hashed = hash_password("")
        assert verify_password("", hashed) is True
        assert verify_password("notempty", hashed) is False


class TestJWT:
    def test_create_and_decode_token(self):
        token = create_access_token(user_id="abc-123", email="user@example.com")
        assert isinstance(token, str)

        payload = decode_token(token)
        assert payload["sub"] == "abc-123"
        assert payload["email"] == "user@example.com"
        assert payload["type"] == "access"

    def test_token_has_expiry(self):
        token = create_access_token(user_id="u1", email="test@test.com")
        payload = decode_token(token)
        assert "exp" in payload
        assert "iat" in payload

    def test_invalid_token_raises(self):
        with pytest.raises(AuthenticationError):
            decode_token("not-a-real-token")

    def test_different_users_different_tokens(self):
        t1 = create_access_token(user_id="user-1", email="a@a.com")
        t2 = create_access_token(user_id="user-2", email="b@b.com")
        assert t1 != t2
