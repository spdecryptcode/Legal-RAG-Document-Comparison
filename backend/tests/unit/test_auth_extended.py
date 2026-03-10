"""Additional unit tests for auth service — refresh tokens and token pairs."""

from app.services.auth import (
    create_refresh_token,
    create_token_pair,
    decode_token,
)


class TestRefreshToken:
    def test_create_and_decode(self):
        token = create_refresh_token(user_id="user-42")
        assert isinstance(token, str)

        payload = decode_token(token)
        assert payload["sub"] == "user-42"
        assert payload["type"] == "refresh"
        assert "exp" in payload

    def test_no_email_in_refresh(self):
        token = create_refresh_token(user_id="user-42")
        payload = decode_token(token)
        assert "email" not in payload


class TestTokenPair:
    def test_returns_both_tokens(self):
        pair = create_token_pair(user_id="u1", email="a@b.com")
        assert pair.access_token
        assert pair.refresh_token
        assert pair.access_token != pair.refresh_token
        assert pair.token_type == "bearer"
        assert pair.expires_in > 0

    def test_access_has_email(self):
        pair = create_token_pair(user_id="u1", email="test@test.com")
        payload = decode_token(pair.access_token)
        assert payload["email"] == "test@test.com"
        assert payload["type"] == "access"

    def test_refresh_lacks_email(self):
        pair = create_token_pair(user_id="u1", email="test@test.com")
        payload = decode_token(pair.refresh_token)
        assert "email" not in payload
        assert payload["type"] == "refresh"
