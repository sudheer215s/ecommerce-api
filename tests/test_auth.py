"""Tests for authentication endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class TestUserRegistration:
    """Test user registration."""

    @pytest.mark.asyncio
    async def test_register_user_success(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test successful user registration."""
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 201
        data = response.json()
        assert data["email"] == user_data["email"]
        assert data["full_name"] == user_data["full_name"]
        assert "id" in data
        assert "password" not in data
        assert data["role"] == "customer"
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_register_duplicate_email(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test registration with duplicate email."""
        # Register first user
        await client.post("/api/v1/auth/register", json=user_data)

        # Try to register with same email
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_register_invalid_email(self, client: AsyncClient) -> None:
        """Test registration with invalid email."""
        invalid_data = {
            "email": "not-an-email",
            "full_name": "Test User",
            "password": "testpassword123",
        }

        response = await client.post("/api/v1/auth/register", json=invalid_data)

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_register_short_password(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test registration with short password."""
        user_data["password"] = "short"

        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422


class TestUserLogin:
    """Test user login."""

    @pytest.mark.asyncio
    async def test_login_success(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test successful login."""
        # Register user first
        await client.post("/api/v1/auth/register", json=user_data)

        # Login
        login_data = {"email": user_data["email"], "password": user_data["password"]}
        response = await client.post("/api/v1/auth/login", json=login_data)

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_wrong_password(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test login with wrong password."""
        # Register user first
        await client.post("/api/v1/auth/register", json=user_data)

        # Login with wrong password
        login_data = {"email": user_data["email"], "password": "wrongpassword"}
        response = await client.post("/api/v1/auth/login", json=login_data)

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client: AsyncClient) -> None:
        """Test login with nonexistent user."""
        login_data = {"email": "nonexistent@example.com", "password": "password123"}
        response = await client.post("/api/v1/auth/login", json=login_data)

        assert response.status_code == 401


class TestGetCurrentUser:
    """Test get current user endpoint."""

    @pytest.mark.asyncio
    async def test_get_me_success(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test getting current user with valid token."""
        # Register and login
        await client.post("/api/v1/auth/register", json=user_data)
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": user_data["email"], "password": user_data["password"]},
        )
        access_token = login_response.json()["access_token"]

        # Get current user
        response = await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == user_data["email"]
        assert data["full_name"] == user_data["full_name"]

    @pytest.mark.asyncio
    async def test_get_me_without_token(self, client: AsyncClient) -> None:
        """Test getting current user without token."""
        response = await client.get("/api/v1/auth/me")

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_get_me_invalid_token(self, client: AsyncClient) -> None:
        """Test getting current user with invalid token."""
        response = await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer invalid_token"}
        )

        assert response.status_code == 401


class TestRefreshToken:
    """Test refresh token endpoint."""

    @pytest.mark.asyncio
    async def test_refresh_token_success(
        self, client: AsyncClient, user_data: dict[str, str]
    ) -> None:
        """Test refreshing access token."""
        # Register and login
        await client.post("/api/v1/auth/register", json=user_data)
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": user_data["email"], "password": user_data["password"]},
        )
        refresh_token = login_response.json()["refresh_token"]

        # Refresh token
        response = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data

    @pytest.mark.asyncio
    async def test_refresh_token_invalid(self, client: AsyncClient) -> None:
        """Test refreshing with invalid token."""
        response = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": "invalid_token"}
        )

        assert response.status_code == 401




