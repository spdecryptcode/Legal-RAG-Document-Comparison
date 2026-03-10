"""Integration test for the health endpoint."""

import pytest
import pytest_asyncio


@pytest.mark.asyncio
async def test_health_endpoint(client):
    """Basic health check should return 200."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("healthy", "degraded", "unhealthy")


@pytest.mark.asyncio
async def test_auth_register_and_login(client):
    """Test user registration + login flow."""
    # Register
    reg_resp = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "password": "testpassword123",
        "full_name": "Test User",
    })
    assert reg_resp.status_code in (200, 201)

    # Login
    login_resp = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "testpassword123",
    })
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert "access_token" in data
    assert "refresh_token" in data
